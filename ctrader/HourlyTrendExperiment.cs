using System;
using cAlgo.API;
using cAlgo.API.Indicators;

namespace cAlgo.Robots
{
    [Robot(TimeZone = TimeZones.UTC, AccessRights = AccessRights.None)]
    public class HourlyTrendExperiment : Robot
    {
        [Parameter("Adaptive filters and exits", DefaultValue = true)]
        public bool Adaptive { get; set; }

        const string Label = "HourlyTrendExperiment";
        ExponentialMovingAverage fast, slow;
        AverageTrueRange atr;
        SimpleMovingAverage normal;
        DateTime day;
        double initialEquity, risk;
        int opened;

        protected override void OnStart()
        {
            if (!IsBacktesting || TimeFrame != TimeFrame.Hour || Account.Asset.Name != "USD" ||
                Array.IndexOf(new[] {"GBPUSD", "EURUSD", "AUDUSD", "NZDUSD"}, SymbolName) < 0)
            {
                Print("Tester only. Use H1, a supported USD quote pair and USD deposit.");
                Stop();
                return;
            }
            fast = Indicators.ExponentialMovingAverage(Bars.ClosePrices, 50);
            slow = Indicators.ExponentialMovingAverage(Bars.ClosePrices, 200);
            atr = Indicators.AverageTrueRange(14, MovingAverageType.Simple);
            normal = Indicators.SimpleMovingAverage(atr.Result, 100);
        }

        protected override void OnBar()
        {
            if (!IsBacktesting || Bars.Count < 214) return;
            int n = Bars.Count - 1;
            int i = n - 1;
            var now = Bars.OpenTimes[n];
            if (now.Date != day)
            {
                day = now.Date;
                initialEquity = Account.Equity;
            }

            double c = Bars.ClosePrices[i];
            double a = atr.Result[i];
            var pos = Positions.Find(Label, SymbolName);
            if (pos != null)
            {
                int sign = pos.TradeType == TradeType.Buy ? 1 : -1;
                if (n - opened >= 24 || (now.DayOfWeek == DayOfWeek.Friday && now.Hour >= 20))
                {
                    var close = ClosePosition(pos);
                    if (!close.IsSuccessful) Print("Close failed: {0}", close.Error);
                    return;
                }
                if (Adaptive && sign * (c - pos.EntryPrice) >= risk && pos.StopLoss.HasValue)
                {
                    double next = Math.Round(c - sign * 2 * a, Symbol.Digits);
                    if (sign * (next - pos.StopLoss.Value) > 0)
                    {
                        var move = pos.ModifyStopLossPrice(next);
                        if (!move.IsSuccessful) Print("Trail rejected: {0}", move.Error);
                    }
                }
                return;
            }

            if (now.Hour < 7 || now.Hour >= 17 || now.DayOfWeek == DayOfWeek.Sunday ||
                now.DayOfWeek == DayOfWeek.Saturday || (now - Bars.OpenTimes[i]).TotalHours != 1 ||
                Account.Equity <= initialEquity * .99 || Symbol.Spread > Symbol.PipSize ||
                !(a > 0)) return;

            bool above = c > fast.Result[i];
            if (above == (Bars.ClosePrices[i-1] > fast.Result[i-1])) return;
            int direction = above ? 1 : -1;
            if (Adaptive && !(direction * (fast.Result[i] - slow.Result[i]) > 0 &&
                direction * (slow.Result[i] - slow.Result[i-12]) > 0 &&
                a >= .75 * normal.Result[i] && a <= 1.5 * normal.Result[i])) return;

            risk = Math.Max(8 * Symbol.PipSize, 2 * a);
            double reference = above ? Symbol.Ask : Symbol.Bid;
            double perUnit = risk + 5 * Symbol.PipSize + reference * .00006;
            double budget = Account.Equity * .0025;
            double raw = budget / perUnit;
            if (!(raw >= Symbol.VolumeInUnitsMin && raw <= Symbol.VolumeInUnitsMax)) return;
            double units = Symbol.NormalizeVolumeInUnits(raw, RoundingMode.Down);
            if (!(units >= Symbol.VolumeInUnitsMin && units <= raw && units * perUnit <= budget)) return;

            double pips = risk / Symbol.PipSize;
            var order = ExecuteMarketRangeOrder(above ? TradeType.Buy : TradeType.Sell,
                SymbolName, units, 2, reference, Label, pips, pips * (Adaptive ? 1.5 : 2));
            if (!order.IsSuccessful) { Print("Entry rejected: {0}", order.Error); return; }
            opened = n;
            if (!order.Position.StopLoss.HasValue || !order.Position.TakeProfit.HasValue)
            {
                var exit = ClosePosition(order.Position);
                Print("Protection missing. Emergency close succeeded: {0}", exit.IsSuccessful);
                Stop();
            }
        }
    }
}
