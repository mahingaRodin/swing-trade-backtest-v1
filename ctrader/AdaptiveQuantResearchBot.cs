using System;
using System.Linq;
using cAlgo.API;

namespace cAlgo.Robots
{
    [Robot(TimeZone = TimeZones.UTC, AccessRights = AccessRights.None)]
    public class AdaptiveQuantResearchBot : Robot
    {
        [Parameter("Symbol", DefaultValue = "GBPUSD")] public string ExpectedSymbol { get; set; }
        [Parameter("Swing mode", DefaultValue = false)] public bool Swing { get; set; }
        [Parameter("Tester orders only", DefaultValue = false)] public bool TesterOrders { get; set; }
        [Parameter("Trail after 1R", DefaultValue = false)] public bool Trail { get; set; }
        const string Label = "V2Research";
        Bars setup, macro, daily;
        DateTime day, week, pause, seen;
        double startDay, startWeek, peak, unitRisk, lastAtr, best, worst;
        int losses;
        bool locked;

        protected override void OnStart()
        {
            Print("SPEC,{0},{1},{2},{3},{4},{5},{6}", SymbolName, Symbol.TickSize, Symbol.LotSize,
                Symbol.VolumeInUnitsMin, Symbol.VolumeInUnitsStep, Symbol.VolumeInUnitsMax, Symbol.MinStopLossDistance);
            if (SymbolName != ExpectedSymbol || (SymbolName != "GBPUSD" && SymbolName != "EURUSD") ||
                Account.Asset.Name != "USD" || TimeFrame != (Swing ? TimeFrame.Hour : TimeFrame.Minute15) ||
                (TesterOrders && !IsBacktesting))
            {
                Print("Blocked. Check symbol, USD deposit, chart period and tester mode.");
                Stop();
                return;
            }
            setup = MarketData.GetBars(Swing ? TimeFrame.Hour4 : TimeFrame.Hour);
            macro = MarketData.GetBars(Swing ? TimeFrame.Daily : TimeFrame.Hour4);
            daily = MarketData.GetBars(TimeFrame.Daily);
            peak = Account.Equity;
            Positions.Closed += e => {
                if (!IsBacktesting || !TesterOrders || e.Position.Label != Label || e.Position.SymbolName != SymbolName) return;
                double net = e.Position.NetProfit;
                losses = net < 0 ? losses + 1 : net > 0 ? 0 : losses;
                if (losses >= 3) pause = Server.Time.AddHours(24);
                Print("CLOSE,{0:o},{1},{2},{3}", Server.Time, net, worst, best);
            };
        }

        protected override void OnTick()
        {
            if (!IsBacktesting || !TesterOrders) return;
            var now = Server.Time;
            var monday = now.Date.AddDays(-(((int)now.DayOfWeek + 6) % 7));
            double eq = Account.Equity;
            if (now.Date != day) { day = now.Date; startDay = eq; }
            if (monday != week) { week = monday; startWeek = eq; }
            peak = Math.Max(eq, peak);
            locked |= eq <= peak * .95;
            var pos = Positions.Find(Label, SymbolName);
            if (pos == null) return;
            worst = Math.Min(worst, pos.NetProfit);
            best = Math.Max(best, pos.NetProfit);
            if (locked || now.Hour >= 20 || pos.EntryTime.Date != now.Date ||
                !pos.StopLoss.HasValue || !pos.TakeProfit.HasValue)
            {
                if (!ClosePosition(pos).IsSuccessful) { locked = true; Print("Exit failed. Retrying next tick."); }
                return;
            }
            int sign = pos.TradeType == TradeType.Buy ? 1 : -1;
            double quote = sign == 1 ? Symbol.Bid : Symbol.Ask;
            if (Trail && sign * (quote - pos.EntryPrice) >= unitRisk)
            {
                double level = Math.Round(quote - sign * lastAtr, Symbol.Digits);
                if (sign * (level - pos.StopLoss.Value) > Symbol.TickSize &&
                    !pos.ModifyStopLossPrice(level).IsSuccessful) Print("Trail rejected");
            }
        }

        static double Ema(Bars bars, int i, int n)
        {
            double value = bars.ClosePrices[0];
            for (int j = 1; j <= i; j++) value += 2.0 / (n + 1) * (bars.ClosePrices[j] - value);
            return value;
        }

        double Atr(int i)
        {
            double sum = 0;
            for (int j = i - 13; j <= i; j++)
                sum += Math.Max(setup.HighPrices[j], setup.ClosePrices[j-1]) -
                       Math.Min(setup.LowPrices[j], setup.ClosePrices[j-1]);
            return sum / 14;
        }

        protected override void OnBar()
        {
            var t = Bars.OpenTimes.LastValue;
            if (setup == null || setup.Count < 202 || macro.Count < 22 || daily.Count < 2 ||
                Bars.Count < 2 || t <= seen || t.Hour < 6 || t.Hour >= 18 ||
                (t.Month == 12 && (t.Day == 24 || t.Day == 25 || t.Day == 31)) ||
                (t.Month == 1 && t.Day == 1) || t.DayOfWeek == DayOfWeek.Saturday ||
                t.DayOfWeek == DayOfWeek.Sunday || Symbol.Spread > .00015) return;
            seen = t;
            var cutoff = t.AddMinutes(Swing ? -60 : -15);
            if (setup.OpenTimes.LastValue != cutoff || Bars.OpenTimes.Last(1) != cutoff) return;
            int i = setup.Count - 2;
            var prices = setup.ClosePrices;
            double c = prices[i], h = setup.HighPrices[i], l = setup.LowPrices[i], a = Atr(i);
            var prior = Enumerable.Range(i-20,20);
            double avg = prior.Average(j => prices[j+1]);
            double sd = Math.Sqrt(prior.Sum(j => Math.Pow(prices[j+1]-avg,2))/19);
            double path = prior.Sum(j => Math.Abs(prices[j+1]-prices[j]));
            if (!(sd > 0 && a > 0 && path > 0)) return;
            double eff = Math.Abs(c-prices[i-20])/path, z = (c-avg)/sd;
            int rank = Enumerable.Range(i-99,100).Count(j => Atr(j)/prices[j] <= a/c);
            if (rank > 98) return;
            double fast = Ema(setup,i,20), slow = Ema(setup,i,50), baseline = Ema(setup,i,200);
            bool strong = eff >= .35, range = !strong && rank < 80 && (rank <= 15 || eff <= .22);
            bool weak = !strong && !range && rank < 80;
            int m = macro.Count-2;
            int bias = Math.Sign(macro.ClosePrices[m]-Ema(macro,m,20));
            int d = Math.Sign(Bars.ClosePrices.Last(1)-Bars.OpenPrices.Last(1));
            if (d == 0) return;
            double top = prior.Max(j => setup.HighPrices[j]), bottom = prior.Min(j => setup.LowPrices[j]);
            double oldTop = prior.Max(j => setup.HighPrices[j-1]), oldLow = prior.Min(j => setup.LowPrices[j-1]);
            bool sweep = d > 0 ? l < daily.LowPrices.Last(1) && c > daily.LowPrices.Last(1) && c > setup.OpenPrices[i]
                                : h > daily.HighPrices.Last(1) && c < daily.HighPrices.Last(1) && c < setup.OpenPrices[i];
            bool retest = d > 0 ? prices[i-1] > oldTop && l <= oldTop+.15*a && c > oldTop
                                : prices[i-1] < oldLow && h >= oldLow-.15*a && c < oldLow;
            bool momentum = d*(fast-slow)>0 && d*(slow-baseline)>0 && d*(c-fast)>0 &&
                            d*(c-prices[i-10])>0 && d*z<2 && (d>0 ? l<=fast : h>=fast);
            string rule = bias==d && (strong || rank>=80) && (d>0 ? c>top : c<bottom) ? "breakout" :
                          range && d*z<=-2 ? "mean2" :
                          bias==d && (strong || weak) && momentum ? "momentum" :
                          bias==d && (strong || weak) && retest ? "retest" :
                          (range || weak) && sweep ? "sweep" : "";
            if (rule=="") return;
            double mid = (Symbol.Bid+Symbol.Ask)/2, dist = 1.5*a;
            if (rule=="sweep") dist = Math.Max(dist,d*(mid-(d>0 ? l : h))+.15*a);
            dist = Math.Ceiling(dist/Symbol.TickSize)*Symbol.TickSize;
            if (Symbol.Spread+.00004+.00006*mid > .35*dist || dist-Symbol.Spread/2 < .0001) return;
            Print("SIGNAL,{0:o},{1},{2},{3},{4},{5}", t,rule,d,rank,eff,dist);
            if (!IsBacktesting || !TesterOrders || locked || Positions.Count>0 || t<pause || day!=t.Date) return;
            double equity = Account.Equity;
            double budget = Math.Min(equity*(losses>=2?.0025:.005),Math.Min(equity-.95*peak,
                Math.Min(equity-.985*startDay,equity-.97*startWeek)));
            double sl = dist+Symbol.Spread/2;
            unitRisk = sl+.00004+.00006*mid;
            if (budget<=0) return;
            var side = d>0 ? TradeType.Buy : TradeType.Sell;
            double units = Symbol.NormalizeVolumeInUnits(budget/unitRisk,RoundingMode.Down);
            if (units<Symbol.VolumeInUnitsMin || units>Symbol.VolumeInUnitsMax ||
                units*unitRisk>budget || Symbol.GetEstimatedMargin(side,units)>Account.FreeMargin) return;
            lastAtr = a;
            worst = best = 0;
            var result = ExecuteMarketRangeOrder(side,SymbolName,units,.2,d>0?Symbol.Ask:Symbol.Bid,
                Label,sl/Symbol.PipSize,(2*dist-Symbol.Spread/2)/Symbol.PipSize);
            if (!result.IsSuccessful) Print("REJECT,{0}",result.Error);
            else if (!result.Position.StopLoss.HasValue || !result.Position.TakeProfit.HasValue)
            {
                locked = true;
                ClosePosition(result.Position);
            }
        }
    }
}
