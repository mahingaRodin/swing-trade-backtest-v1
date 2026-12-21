using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using cAlgo.API;

namespace cAlgo.Robots
{
    [Robot(TimeZone = TimeZones.UTC, AccessRights = AccessRights.None)]
    public class SwingRetestResearchBot : Robot
    {
        private const string Label = "SwingRetestResearch";
        private const int BreakoutLookback = 20;
        private const int ReclaimWindow = 6;
        private const int RsiPeriod = 2;
        private const double RsiOversold = 10.0;
        private const double RsiOverbought = 90.0;
        private const int StructureTargetDailyBars = 5;
        private const double MinimumNetRewardRisk = 1.5;

        [Parameter("Entry model", DefaultValue = "swing_retest")]
        public string EntryModel { get; set; }

        [Parameter("Expected symbol", DefaultValue = "GBPUSD")]
        public string ExpectedSymbol { get; set; }

        [Parameter("Signal timeframe", DefaultValue = "Hour4")]
        public TimeFrame SignalTimeFrame { get; set; }

        [Parameter("Allow order submission", DefaultValue = false)]
        public bool AllowOrderSubmission { get; set; }

        [Parameter("Enable demo execution", DefaultValue = false)]
        public bool EnableDemoExecution { get; set; }

        private bool CanExecute => AllowOrderSubmission && (IsBacktesting ||
            (EnableDemoExecution && !Account.IsLive && SymbolName == "GBPUSD" &&
             Bars.TimeFrame == TimeFrame.Hour4 && RiskPercent > 0 && RiskPercent <= 0.25 &&
             MaximumPositions == 1 && BlockAfterDailyLoss && MaximumDailyLossPercent > 0 &&
             MaximumDailyLossPercent <= 1 && MaximumSpreadPips > 0 && MaximumSpreadPips <= 1 &&
             EstimatedSlippagePips >= 2 && EstimatedCommissionPercentPerSide >= 0.02 &&
             ExitMethod == "fixed_r" && AllowLongs && !AllowShorts));

        [Parameter("Capture chartshots", DefaultValue = true)]
        public bool CaptureChartshots { get; set; }

        [Parameter("Log trade excursions", DefaultValue = false)]
        public bool LogTradeExcursions { get; set; }

        [Parameter("Allow longs", DefaultValue = true)]
        public bool AllowLongs { get; set; }

        [Parameter("Allow shorts", DefaultValue = true)]
        public bool AllowShorts { get; set; }

        [Parameter("EMA period", DefaultValue = 50, MinValue = 2)]
        public int EmaPeriod { get; set; }

        [Parameter("Swing bars left/right", DefaultValue = 5, MinValue = 1)]
        public int SwingBars { get; set; }

        [Parameter("Minimum pullback candles", DefaultValue = 2, MinValue = 2)]
        public int MinimumPullbackCandles { get; set; }

        [Parameter("Maximum bars to bounce", DefaultValue = 50, MinValue = 1)]
        public int MaximumBarsToBounce { get; set; }

        [Parameter("Maximum bars to retest", DefaultValue = 50, MinValue = 1)]
        public int MaximumBarsToRetest { get; set; }

        [Parameter("Maximum bars to confirm", DefaultValue = 20, MinValue = 1)]
        public int MaximumBarsToConfirmation { get; set; }

        [Parameter("Retest mode", DefaultValue = "range_intersects")]
        public string RetestMode { get; set; }

        [Parameter("Allow confirmation on retest bar", DefaultValue = false)]
        public bool AllowSameBarConfirmation { get; set; }

        [Parameter("Invalidate on EMA cross", DefaultValue = true)]
        public bool InvalidateOnEmaCross { get; set; }

        [Parameter("Cancel on opposite setup", DefaultValue = true)]
        public bool CancelOnOppositeSetup { get; set; }

        [Parameter("Allow multiple pending setups", DefaultValue = false)]
        public bool AllowMultipleSetups { get; set; }

        [Parameter("Allow re-entry from setup", DefaultValue = false)]
        public bool AllowReentryFromSetup { get; set; }

        [Parameter("Higher timeframe", DefaultValue = "Daily")]
        public TimeFrame HigherTimeFrame { get; set; }

        [Parameter("Higher timeframe EMA period", DefaultValue = 50, MinValue = 2)]
        public int HigherTimeframeEmaPeriod { get; set; }

        [Parameter("Require higher timeframe trend", DefaultValue = true)]
        public bool RequireHigherTimeframeTrend { get; set; }

        [Parameter("Require higher timeframe slope", DefaultValue = true)]
        public bool RequireHigherTimeframeSlope { get; set; }

        [Parameter("Minimum confirmation body (ATR)", DefaultValue = 0.25, MinValue = 0)]
        public double MinimumConfirmationBodyAtr { get; set; }

        [Parameter("Minimum EMA distance (ATR)", DefaultValue = 0.10, MinValue = 0)]
        public double MinimumConfirmationEmaDistanceAtr { get; set; }

        [Parameter("ATR period", DefaultValue = 14, MinValue = 1)]
        public int AtrPeriod { get; set; }

        [Parameter("Stop buffer ATR", DefaultValue = 0.75, MinValue = 0)]
        public double StopBufferAtr { get; set; }

        [Parameter("Stop method", DefaultValue = "swing_zone_buffer")]
        public string StopMethod { get; set; }

        [Parameter("ATR stop multiplier", DefaultValue = 1.5, MinValue = 0.1)]
        public double AtrStopMultiplier { get; set; }

        [Parameter("Exit method", DefaultValue = "fixed_r")]
        public string ExitMethod { get; set; }

        [Parameter("Target R multiple", DefaultValue = 2.0, MinValue = 0.1)]
        public double TargetR { get; set; }

        [Parameter("Maximum hold bars", DefaultValue = 60, MinValue = 1)]
        public int MaximumHoldBars { get; set; }

        [Parameter("Risk percent per trade", DefaultValue = 1.0, MinValue = 0.01, MaxValue = 100)]
        public double RiskPercent { get; set; }

        [Parameter("Maximum spread (pips)", DefaultValue = 1.0, MinValue = 0)]
        public double MaximumSpreadPips { get; set; }

        [Parameter("Estimated slippage per fill (pips)", DefaultValue = 2.0, MinValue = 0)]
        public double EstimatedSlippagePips { get; set; }

        [Parameter("Maximum positions", DefaultValue = 1, MinValue = 1)]
        public int MaximumPositions { get; set; }

        [Parameter("Maximum daily loss (%)", DefaultValue = 2.0, MinValue = 0.01)]
        public double MaximumDailyLossPercent { get; set; }

        [Parameter("Block entries after daily loss", DefaultValue = true)]
        public bool BlockAfterDailyLoss { get; set; }

        [Parameter("Estimated commission per side (%)", DefaultValue = 0.02, MinValue = 0)]
        public double EstimatedCommissionPercentPerSide { get; set; }

        private readonly List<Pivot> _pivots = new List<Pivot>();
        private readonly List<Setup> _setups = new List<Setup>();
        private readonly List<double> _emaValues = new List<double>();
        private readonly List<double> _atrValues = new List<double>();
        private readonly List<double> _trueRanges = new List<double>();
        private readonly List<double> _rsiValues = new List<double>();
        private double _averageGain;
        private double _averageLoss;
        private readonly HashSet<string> _submittedSignals = new HashSet<string>();
        private readonly Dictionary<int, int> _positionEntryBars = new Dictionary<int, int>();
        private readonly Dictionary<int, TradeExcursion> _tradeExcursions =
            new Dictionary<int, TradeExcursion>();
        private int _lastProcessedIndex = -1;
        private int _nextSetupId = 1;
        private DateTime _currentUtcDate;
        private double _dayStartEquity;
        private bool _dailyLossBlocked;
        private Bars _higherBars;
        private Bars _dailyBars;
        private DateTime _lastRejectionLongDay = DateTime.MinValue;
        private DateTime _lastRejectionShortDay = DateTime.MinValue;
        private Signal _pendingDailyRejection;
        private Breakout _pendingBreakout;

        protected override void OnStart()
        {
            if (AllowOrderSubmission && !CanExecute)
            {
                Print("Stopped: orders require backtesting or a demo account with demo safeguards enabled. Live execution blocked.");
                Stop();
                return;
            }

            if (EntryModel != "swing_retest" && EntryModel != "breakout_reclaim" &&
                EntryModel != "rsi_pullback" && EntryModel != "daily_range_rejection" &&
                EntryModel != "daily_range_target" && EntryModel != "daily_range_confirmation" &&
                EntryModel != "swing_retest_structure")
            {
                Print("Stopped: unsupported entry model {0}.", EntryModel);
                Stop();
                return;
            }

            if (EntryModel == "daily_range_target" &&
                (StopMethod != "swing_zone_buffer" || ExitMethod != "fixed_r"))
            {
                Print("Stopped: daily_range_target requires swing_zone_buffer and fixed_r settings.");
                Stop();
                return;
            }

            if (!string.IsNullOrWhiteSpace(ExpectedSymbol) &&
                !string.Equals(SymbolName, ExpectedSymbol, StringComparison.OrdinalIgnoreCase))
            {
                Print("Stopped: chart symbol {0} does not match configured symbol {1}.", SymbolName, ExpectedSymbol);
                Stop();
                return;
            }

            if (!string.Equals(Bars.TimeFrame.ToString(), SignalTimeFrame.ToString(), StringComparison.OrdinalIgnoreCase))
            {
                Print("Stopped: chart timeframe {0} does not match configured timeframe {1}.", Bars.TimeFrame, SignalTimeFrame);
                Stop();
                return;
            }

            if (Positions.FindAll(Label, SymbolName).Length > 0)
            {
                Print("Stopped: existing bot positions cannot be time-managed after this instance starts.");
                Stop();
                return;
            }

            if (!AllowLongs && !AllowShorts)
            {
                Print("Stopped: both trading directions are disabled.");
                Stop();
                return;
            }

            if (RequireHigherTimeframeTrend &&
                string.Equals(HigherTimeFrame.ToString(), SignalTimeFrame.ToString(),
                    StringComparison.OrdinalIgnoreCase))
            {
                Print("Stopped: higher timeframe must differ from signal timeframe.");
                Stop();
                return;
            }

            if (RetestMode != "range_intersects" &&
                RetestMode != "body_intersects" &&
                RetestMode != "close_in_zone")
            {
                Print("Stopped: unsupported retest mode {0}.", RetestMode);
                Stop();
                return;
            }

            if (StopMethod != "swing_zone_buffer" && StopMethod != "atr")
            {
                Print("Stopped: unsupported stop method {0}.", StopMethod);
                Stop();
                return;
            }

            if (ExitMethod != "fixed_r" && ExitMethod != "opposite_signal")
            {
                Print("Stopped: unsupported exit method {0}.", ExitMethod);
                Stop();
                return;
            }

            if (!string.Equals(Account.Asset.Name, Symbol.QuoteAsset.Name,
                    StringComparison.OrdinalIgnoreCase))
            {
                Print(
                    "Stopped: this cBot's commission sizing requires account currency " +
                    "({0}) to match symbol quote currency ({1}).",
                    Account.Asset.Name, Symbol.QuoteAsset.Name);
                Stop();
                return;
            }

            _currentUtcDate = Server.Time.Date;
            _dayStartEquity = Account.Equity;
            if (RequireHigherTimeframeTrend)
                _higherBars = MarketData.GetBars(HigherTimeFrame, SymbolName);
            if (EntryModel == "daily_range_rejection" || EntryModel == "daily_range_target" ||
                EntryModel == "daily_range_confirmation")
                _dailyBars = MarketData.GetBars(TimeFrame.Daily, SymbolName);
            Positions.Opened += OnPositionOpened;
            Positions.Closed += OnPositionClosed;
            Print(
                "Research cBot started. Symbol={0}, timeframe={1}, order submission={2}, " +
                "EMA={3}, entry model={4}, risk={5}% account currency={6}.",
                SymbolName, Bars.TimeFrame, AllowOrderSubmission, EmaPeriod, EntryModel,
                RiskPercent, Account.Asset.Name);
            Print(
                "Symbol specifications from cTrader: pip size={0}, pip value={1}, volume min={2}, " +
                "volume step={3}, volume max={4}. PipValue is fixed at cBot start by the platform.",
                Symbol.PipSize, Symbol.PipValue, Symbol.VolumeInUnitsMin,
                Symbol.VolumeInUnitsStep, Symbol.VolumeInUnitsMax);
            Print(
                "Costs/safeguards: spread cap={0} pips, estimated slippage={1} pips/fill, " +
                "estimated commission={2}%/side, max positions={3}, daily loss cap={4}%.",
                MaximumSpreadPips, EstimatedSlippagePips,
                EstimatedCommissionPercentPerSide, MaximumPositions, MaximumDailyLossPercent);
        }

        protected override void OnBar()
        {
            // OnBar includes the forming bar and gives access to its entry timestamp.
            int closedIndex = Bars.Count - 2;
            if (closedIndex < 0 || closedIndex <= _lastProcessedIndex)
                return;

            for (int index = _lastProcessedIndex + 1; index <= closedIndex; index++)
            {
                UpdateIndicators(index);
                IEnumerable<Signal> signals = EntryModel switch
                {
                    "breakout_reclaim" => ProcessBreakoutReclaim(index),
                    "rsi_pullback" => ProcessRsiPullback(index),
                    "daily_range_rejection" => ProcessDailyRangeRejection(index),
                    "daily_range_target" => ProcessDailyRangeRejection(index),
                    "daily_range_confirmation" => ProcessDailyRangeConfirmation(index),
                    _ => ProcessClosedBar(index)
                };
                if (CanExecute)
                    ManageTimeStops(index);

                foreach (var signal in signals)
                {
                    if (index != closedIndex)
                    {
                        Print("Signal {0} at {1} skipped: callback is processing a later bar; no stale market entry.",
                            signal.SetupId, Bars.OpenTimes[index]);
                        continue;
                    }

                    if (EntryModel == "swing_retest_structure" && !HasDirectionalSwingStructure(signal.Direction))
                    {
                        Print("{0} skipped at {1}: the latest confirmed H4 swing highs and lows do not both progress {2}.",
                            signal.SetupId, Bars.OpenTimes[index], signal.Direction == "long" ? "higher" : "lower");
                        continue;
                    }

                    SubmitSignal(signal, index);
                }
            }

            _lastProcessedIndex = closedIndex;
        }

        protected override void OnTick()
        {
            if (AllowOrderSubmission && BlockAfterDailyLoss)
                IsDailyLossLimitReached();

            if (_tradeExcursions.Count == 0)
                return;

            double bid = Symbol.Bid;
            double ask = Symbol.Ask;
            foreach (TradeExcursion excursion in _tradeExcursions.Values)
                excursion.Observe(bid, ask);
        }

        protected override void OnError(Error error)
        {
            Print("cTrader error: {0}", error.Code);
        }

        private bool HasDirectionalSwingStructure(string direction)
        {
            // The caller has processed all pivots confirmed through the signal candle.
            var highs = _pivots.Where(pivot => pivot.Kind == "high").TakeLast(2).ToArray();
            var lows = _pivots.Where(pivot => pivot.Kind == "low").TakeLast(2).ToArray();
            if (highs.Length != 2 || lows.Length != 2)
                return false;

            return direction == "long"
                ? highs[1].Price > highs[0].Price && lows[1].Price > lows[0].Price
                : highs[1].Price < highs[0].Price && lows[1].Price < lows[0].Price;
        }

        private void UpdateIndicators(int index)
        {
            while (_emaValues.Count <= index)
            {
                int current = _emaValues.Count;
                double close = Bars.ClosePrices[current];
                if (current == EmaPeriod - 1)
                {
                    double sum = 0;
                    for (int i = 0; i < EmaPeriod; i++)
                        sum += Bars.ClosePrices[i];
                    _emaValues.Add(sum / EmaPeriod);
                }
                else if (current >= EmaPeriod)
                {
                    double alpha = 2.0 / (EmaPeriod + 1.0);
                    _emaValues.Add(alpha * close + (1.0 - alpha) * _emaValues[current - 1]);
                }
                else
                {
                    _emaValues.Add(double.NaN);
                }

                double trueRange;
                if (current == 0)
                {
                    trueRange = Bars.HighPrices[current] - Bars.LowPrices[current];
                }
                else
                {
                    double high = Bars.HighPrices[current];
                    double low = Bars.LowPrices[current];
                    double previousClose = Bars.ClosePrices[current - 1];
                    trueRange = Math.Max(high - low,
                        Math.Max(Math.Abs(high - previousClose), Math.Abs(low - previousClose)));
                }
                _trueRanges.Add(trueRange);

                if (current == AtrPeriod - 1)
                {
                    double sum = 0;
                    for (int i = 0; i < AtrPeriod; i++)
                        sum += _trueRanges[i];
                    _atrValues.Add(sum / AtrPeriod);
                }
                else if (current >= AtrPeriod)
                {
                    _atrValues.Add((_atrValues[current - 1] * (AtrPeriod - 1) + trueRange) / AtrPeriod);
                }
                else
                {
                    _atrValues.Add(double.NaN);
                }

                if (EntryModel == "rsi_pullback")
                    UpdateRsi(current);
            }
        }

        private IEnumerable<Signal> ProcessDailyRangeConfirmation(int index)
        {
            Signal rejection = _pendingDailyRejection;
            _pendingDailyRejection = null;

            if (rejection != null && index == rejection.SignalIndex + 1)
            {
                bool isLong = rejection.Direction == "long";
                double close = Bars.ClosePrices[index];
                bool confirmed = isLong
                    ? close > rejection.ZoneTop && Bars.LowPrices[index] > rejection.ZoneBottom
                    : close < rejection.ZoneBottom && Bars.HighPrices[index] < rejection.ZoneTop;
                if (confirmed && IsHigherTimeFrameTrendAligned(rejection.Direction, index))
                {
                    rejection.SignalIndex = index;
                    rejection.SignalTime = Bars.OpenTimes[index];
                    Print("{0} confirmed on the next H4 candle at {1}.", rejection.SetupId, rejection.SignalTime);
                    yield return rejection;
                    yield break;
                }

                Print("{0} expired without confirmation on the next H4 candle.", rejection.SetupId);
            }

            _pendingDailyRejection = ProcessDailyRangeRejection(index).FirstOrDefault();
        }

        private IEnumerable<Signal> ProcessDailyRangeRejection(int index)
        {
            double atr = _atrValues[index];
            if (double.IsNaN(atr) || atr <= 0)
                yield break;

            int previousDay = GetCompletedBarIndex(_dailyBars, Bars.OpenTimes[index]);
            if (previousDay < 0)
                yield break;

            bool useStructureTarget = EntryModel == "daily_range_target";
            if (useStructureTarget && previousDay + 1 < StructureTargetDailyBars)
                yield break;

            DateTime referenceDay = _dailyBars.OpenTimes[previousDay];
            double rangeLow = _dailyBars.LowPrices[previousDay];
            double rangeHigh = _dailyBars.HighPrices[previousDay];
            double open = Bars.OpenPrices[index];
            double close = Bars.ClosePrices[index];
            double low = Bars.LowPrices[index];
            double high = Bars.HighPrices[index];
            double body = close - open;
            double minimumBody = MinimumConfirmationBodyAtr * atr;
            if (close <= rangeLow || close >= rangeHigh)
                yield break;

            string direction;
            double boundary;
            if (AllowLongs && referenceDay != _lastRejectionLongDay &&
                open >= rangeLow && low < rangeLow && body > 0 && body >= minimumBody)
            {
                direction = "long";
                boundary = rangeLow;
            }
            else if (AllowShorts && referenceDay != _lastRejectionShortDay &&
                open <= rangeHigh && high > rangeHigh && body < 0 && -body >= minimumBody)
            {
                direction = "short";
                boundary = rangeHigh;
            }
            else
            {
                yield break;
            }

            if (!IsHigherTimeFrameTrendAligned(direction, index))
                yield break;

            if (direction == "long")
                _lastRejectionLongDay = referenceDay;
            else
                _lastRejectionShortDay = referenceDay;

            string setupId = "DR-" + index;
            double? structureTarget = null;
            if (useStructureTarget)
            {
                bool isLong = direction == "long";
                double target = isLong ? rangeHigh : rangeLow;
                for (int day = previousDay - 1; day > previousDay - StructureTargetDailyBars; day--)
                {
                    target = isLong
                        ? Math.Max(target, _dailyBars.HighPrices[day])
                        : Math.Min(target, _dailyBars.LowPrices[day]);
                }
                structureTarget = target;
            }

            Print("{0} {1} prior daily range rejection at {2}, boundary={3}.",
                setupId, direction, Bars.OpenTimes[index], boundary);
            yield return new Signal
            {
                SetupId = setupId,
                Direction = direction,
                SignalIndex = index,
                SignalTime = Bars.OpenTimes[index],
                ZoneBottom = low,
                ZoneTop = high,
                Atr = atr,
                StructureTarget = structureTarget
            };
        }

        private void UpdateRsi(int index)
        {
            if (index > 0)
            {
                double change = Bars.ClosePrices[index] - Bars.ClosePrices[index - 1];
                double gain = Math.Max(change, 0);
                double loss = Math.Max(-change, 0);
                if (index <= RsiPeriod)
                {
                    _averageGain += gain / RsiPeriod;
                    _averageLoss += loss / RsiPeriod;
                }
                else
                {
                    _averageGain = (_averageGain * (RsiPeriod - 1) + gain) / RsiPeriod;
                    _averageLoss = (_averageLoss * (RsiPeriod - 1) + loss) / RsiPeriod;
                }
            }

            double total = _averageGain + _averageLoss;
            _rsiValues.Add(index < RsiPeriod ? double.NaN
                : total == 0 ? 50.0 : 100.0 * _averageGain / total);
        }

        private IEnumerable<Signal> ProcessRsiPullback(int index)
        {
            double atr = _atrValues[index];
            if (index <= RsiPeriod || double.IsNaN(atr) || atr <= 0)
                yield break;

            double previousRsi = _rsiValues[index - 1];
            double rsi = _rsiValues[index];
            string direction;
            if (AllowLongs && previousRsi <= RsiOversold && rsi > RsiOversold)
                direction = "long";
            else if (AllowShorts && previousRsi >= RsiOverbought && rsi < RsiOverbought)
                direction = "short";
            else
                yield break;

            if (!IsHigherTimeFrameTrendAligned(direction, index))
                yield break;

            double low = Bars.LowPrices[index];
            double high = Bars.HighPrices[index];
            bool isLong = direction == "long";
            int prior = index - 1;
            while (prior >= RsiPeriod &&
                (isLong ? _rsiValues[prior] <= RsiOversold : _rsiValues[prior] >= RsiOverbought))
            {
                low = Math.Min(low, Bars.LowPrices[prior]);
                high = Math.Max(high, Bars.HighPrices[prior]);
                prior--;
            }

            string setupId = "RSI-" + index;
            Print("{0} {1} RSI pullback ended at {2}, RSI {3:F2} to {4:F2}.",
                setupId, direction, Bars.OpenTimes[index], previousRsi, rsi);
            yield return new Signal
            {
                SetupId = setupId,
                Direction = direction,
                SignalIndex = index,
                SignalTime = Bars.OpenTimes[index],
                ZoneBottom = low,
                ZoneTop = high,
                Atr = atr
            };
        }

        private IEnumerable<Signal> ProcessBreakoutReclaim(int index)
        {
            double atr = _atrValues[index];
            double ema = _emaValues[index];
            if (index < BreakoutLookback || double.IsNaN(ema) || double.IsNaN(atr) || atr <= 0)
                yield break;

            double close = Bars.ClosePrices[index];
            double open = Bars.OpenPrices[index];
            double low = Bars.LowPrices[index];
            double high = Bars.HighPrices[index];

            if (_pendingBreakout != null)
            {
                Breakout breakout = _pendingBreakout;
                bool isLong = breakout.Direction == "long";
                double signedDistance = isLong ? close - breakout.Level : breakout.Level - close;
                if (index - breakout.Index > ReclaimWindow || signedDistance <= 0 ||
                    !IsHigherTimeFrameTrendAligned(breakout.Direction, index))
                {
                    _pendingBreakout = null;
                }
                else
                {
                    bool touched = isLong ? low <= breakout.Level : high >= breakout.Level;
                    double body = isLong ? close - open : open - close;
                    double emaDistance = isLong ? close - ema : ema - close;
                    if (touched && body > 0 && body >= MinimumConfirmationBodyAtr * atr &&
                        emaDistance > 0 && emaDistance >= MinimumConfirmationEmaDistanceAtr * atr)
                    {
                        _pendingBreakout = null;
                        Print("{0} {1} reclaim at {2}, channel boundary={3}.",
                            breakout.Id, breakout.Direction, Bars.OpenTimes[index], breakout.Level);
                        yield return new Signal
                        {
                            SetupId = breakout.Id,
                            Direction = breakout.Direction,
                            SignalIndex = index,
                            SignalTime = Bars.OpenTimes[index],
                            ZoneBottom = low,
                            ZoneTop = high,
                            Atr = atr,
                            Ema = ema
                        };
                    }
                    yield break;
                }
            }

            double upper = double.NegativeInfinity;
            double lower = double.PositiveInfinity;
            for (int prior = index - BreakoutLookback; prior < index; prior++)
            {
                upper = Math.Max(upper, Bars.HighPrices[prior]);
                lower = Math.Min(lower, Bars.LowPrices[prior]);
            }

            string direction;
            double level;
            if (AllowLongs && close > upper && close > ema)
            {
                direction = "long";
                level = upper;
            }
            else if (AllowShorts && close < lower && close < ema)
            {
                direction = "short";
                level = lower;
            }
            else
            {
                yield break;
            }

            if (IsHigherTimeFrameTrendAligned(direction, index))
            {
                _pendingBreakout = new Breakout(direction, level, index);
                Print("{0} {1} breakout at {2}, channel boundary={3}.",
                    _pendingBreakout.Id, direction, Bars.OpenTimes[index], level);
            }
        }

        private List<Signal> ProcessClosedBar(int index)
        {
            var signals = new List<Signal>();
            if (index < SwingBars * 2)
                return signals;

            int pivotIndex = index - SwingBars;
            var newPivots = new List<Pivot>();
            if (IsSwingHigh(pivotIndex))
                newPivots.Add(new Pivot("high", pivotIndex, index, Bars.HighPrices[pivotIndex]));
            if (IsSwingLow(pivotIndex))
                newPivots.Add(new Pivot("low", pivotIndex, index, Bars.LowPrices[pivotIndex]));
            _pivots.AddRange(newPivots);

            foreach (var pivot in newPivots)
            {
                string direction = pivot.Kind == "high" ? "long" : "short";
                bool enabled = direction == "long" ? AllowLongs : AllowShorts;
                double ema = _emaValues[index];
                bool trendOk = !double.IsNaN(ema) &&
                    (direction == "long" ? Bars.ClosePrices[index] > ema : Bars.ClosePrices[index] < ema);
                bool higherTrendOk = IsHigherTimeFrameTrendAligned(direction, index);
                if (!enabled || !trendOk || !higherTrendOk)
                    continue;

                if (CancelOnOppositeSetup)
                {
                    foreach (var other in _setups.Where(s => s.Stage != SetupStage.Done && s.Direction != direction))
                        Cancel(other, index, "opposite_direction_setup");
                }

                if (!AllowMultipleSetups && _setups.Any(s => s.Stage != SetupStage.Done))
                {
                    Print("S{0:D6} rejected at {1}: another setup is active.",
                        _nextSetupId, Bars.OpenTimes[index]);
                    _nextSetupId++;
                    continue;
                }

                var setup = new Setup
                {
                    SetupId = "S" + _nextSetupId.ToString("D6"),
                    Direction = direction,
                    Stage = SetupStage.Pullback,
                    SwingIndex = pivot.Index,
                    SwingConfirmedAt = index,
                    LastProcessedIndex = index
                };
                _nextSetupId++;
                Print("{0} candidate created: {1} swing confirmed at {2}, price={3}.",
                    setup.SetupId, direction, Bars.OpenTimes[index], pivot.Price);

                int count = 0;
                for (int j = pivot.Index + 1; j <= index; j++)
                {
                    bool opposing = direction == "long"
                        ? Bars.ClosePrices[j] < Bars.OpenPrices[j]
                        : Bars.ClosePrices[j] > Bars.OpenPrices[j];
                    count = opposing ? count + 1 : 0;
                    setup.PullbackCount = count;
                    if (count == MinimumPullbackCandles && setup.PullbackQualifiedAt < 0)
                        setup.PullbackQualifiedAt = j;
                }
                setup.LastProcessedIndex = index;
                if (setup.PullbackQualifiedAt >= 0)
                {
                    setup.Stage = SetupStage.Bounce;
                    Print("{0} pullback qualified at {1}.", setup.SetupId, Bars.OpenTimes[index]);
                }
                _setups.Add(setup);
            }

            foreach (var setup in _setups.ToArray())
            {
                if (setup.Stage == SetupStage.Done)
                    continue;

                if (index - setup.SwingIndex > MaximumBarsToBounce &&
                    (setup.Stage == SetupStage.Pullback || setup.Stage == SetupStage.Bounce))
                {
                    Cancel(setup, index, "bounce_timeout");
                    continue;
                }

                if (setup.Stage == SetupStage.Pullback && index > setup.LastProcessedIndex)
                {
                    bool opposing = setup.Direction == "long"
                        ? Bars.ClosePrices[index] < Bars.OpenPrices[index]
                        : Bars.ClosePrices[index] > Bars.OpenPrices[index];
                    setup.PullbackCount = opposing ? setup.PullbackCount + 1 : 0;
                    if (setup.PullbackCount >= MinimumPullbackCandles)
                    {
                        setup.PullbackQualifiedAt = index - MinimumPullbackCandles + 1;
                        setup.Stage = SetupStage.Bounce;
                        Print("{0} pullback qualified at {1}.", setup.SetupId, Bars.OpenTimes[index]);
                    }
                    setup.LastProcessedIndex = index;
                }

                if (setup.Stage == SetupStage.Bounce)
                {
                    string expectedKind = setup.Direction == "long" ? "low" : "high";
                    var bounce = _pivots
                        .Where(p => p.Kind == expectedKind &&
                                    p.Index > setup.PullbackQualifiedAt &&
                                    p.ConfirmedAt <= index)
                        .OrderBy(p => p.Index)
                        .FirstOrDefault();
                    if (bounce != null)
                    {
                        setup.BounceIndex = bounce.Index;
                        setup.BounceConfirmedAt = bounce.ConfirmedAt;
                        setup.ZoneBottom = setup.Direction == "long"
                            ? Bars.LowPrices[bounce.Index]
                            : Math.Min(Bars.OpenPrices[bounce.Index], Bars.ClosePrices[bounce.Index]);
                        setup.ZoneTop = setup.Direction == "long"
                            ? Math.Max(Bars.OpenPrices[bounce.Index], Bars.ClosePrices[bounce.Index])
                            : Bars.HighPrices[bounce.Index];
                        setup.ZoneActiveFrom = index + 1;
                        setup.Stage = SetupStage.Retest;
                        Print("{0} first bounce swing confirmed at {1}; retest zone=[{2}, {3}].",
                            setup.SetupId, Bars.OpenTimes[index], setup.ZoneBottom, setup.ZoneTop);
                    }
                }

                if ((setup.Stage != SetupStage.Retest && setup.Stage != SetupStage.Confirmation) ||
                    index < setup.ZoneActiveFrom)
                    continue;

                double close = Bars.ClosePrices[index];
                double emaAtBar = _emaValues[index];
                bool zoneBroken = setup.Direction == "long"
                    ? close < setup.ZoneBottom
                    : close > setup.ZoneTop;
                if (zoneBroken)
                {
                    Cancel(setup, index, "close_beyond_retest_zone");
                    continue;
                }

                bool emaBroken = !double.IsNaN(emaAtBar) &&
                    (setup.Direction == "long" ? close < emaAtBar : close > emaAtBar);
                if (InvalidateOnEmaCross && emaBroken)
                {
                    Cancel(setup, index, "ema_invalidation");
                    continue;
                }

                if (!setup.RetestSeen && index - setup.BounceConfirmedAt > MaximumBarsToRetest)
                {
                    Cancel(setup, index, "retest_timeout");
                    continue;
                }
                if (setup.RetestSeen && index - setup.FirstRetestIndex > MaximumBarsToConfirmation)
                {
                    Cancel(setup, index, "confirmation_timeout");
                    continue;
                }

                bool retest;
                if (RetestMode == "range_intersects")
                {
                    retest = Bars.LowPrices[index] <= setup.ZoneTop &&
                        Bars.HighPrices[index] >= setup.ZoneBottom;
                }
                else if (RetestMode == "body_intersects")
                {
                    retest = Math.Min(Bars.OpenPrices[index], Bars.ClosePrices[index]) <= setup.ZoneTop &&
                        Math.Max(Bars.OpenPrices[index], Bars.ClosePrices[index]) >= setup.ZoneBottom;
                }
                else
                {
                    retest = close >= setup.ZoneBottom && close <= setup.ZoneTop;
                }
                if (retest && !setup.RetestSeen)
                {
                    setup.RetestSeen = true;
                    setup.FirstRetestIndex = index;
                    setup.Stage = SetupStage.Confirmation;
                    Print("{0} retest detected at {1}.", setup.SetupId, Bars.OpenTimes[index]);
                }

                if (!setup.RetestSeen ||
                    (index == setup.FirstRetestIndex && !AllowSameBarConfirmation))
                    continue;

                bool directionalCandle = setup.Direction == "long"
                    ? close > Bars.OpenPrices[index]
                    : close < Bars.OpenPrices[index];
                if (!directionalCandle)
                    continue;

                bool trendAtConfirmation = setup.Direction == "long"
                    ? close > emaAtBar
                    : close < emaAtBar;
                if (!trendAtConfirmation)
                {
                    Print("{0} confirmation rejected at {1}: EMA trend condition not met.",
                        setup.SetupId, Bars.OpenTimes[index]);
                    if (InvalidateOnEmaCross)
                        Cancel(setup, index, "ema_confirmation_filter");
                    continue;
                }

                double atrAtConfirmation = _atrValues[index];
                if (double.IsNaN(atrAtConfirmation) || atrAtConfirmation <= 0)
                    continue;

                double confirmationBody = Math.Abs(close - Bars.OpenPrices[index]);
                if (confirmationBody < MinimumConfirmationBodyAtr * atrAtConfirmation)
                {
                    Print("{0} confirmation rejected at {1}: body is too small.",
                        setup.SetupId, Bars.OpenTimes[index]);
                    continue;
                }

                double emaDistance = Math.Abs(close - emaAtBar);
                if (emaDistance < MinimumConfirmationEmaDistanceAtr * atrAtConfirmation)
                {
                    Print("{0} confirmation rejected at {1}: too close to EMA.",
                        setup.SetupId, Bars.OpenTimes[index]);
                    continue;
                }

                if (setup.LastSignalIndex == index)
                    continue;

                var signal = new Signal
                {
                    SetupId = setup.SetupId,
                    Direction = setup.Direction,
                    SignalIndex = index,
                    ZoneBottom = setup.ZoneBottom,
                    ZoneTop = setup.ZoneTop,
                    Atr = _atrValues[index],
                    Ema = emaAtBar,
                    SignalTime = Bars.OpenTimes[index]
                };
                signals.Add(signal);
                setup.LastSignalIndex = index;
                Print("{0} {1} signal at completed candle {2}; entry is attempted on the next bar.",
                    setup.SetupId, setup.Direction, Bars.OpenTimes[index]);
                if (!AllowReentryFromSetup)
                    setup.Stage = SetupStage.Done;
            }

            return signals;
        }

        private bool IsHigherTimeFrameTrendAligned(string direction, int signalIndex)
        {
            if (!RequireHigherTimeframeTrend)
                return true;

            try
            {
                Bars higherBars = _higherBars;
                int completedIndex = GetCompletedBarIndex(higherBars, Bars.OpenTimes[signalIndex]);
                if (completedIndex + 1 < HigherTimeframeEmaPeriod ||
                    (RequireHigherTimeframeSlope && completedIndex < HigherTimeframeEmaPeriod))
                {
                    Print("Higher timeframe trend unavailable: not enough completed bars.");
                    return false;
                }

                double ema = CalculateHigherTimeframeEma(higherBars, completedIndex);
                double close = higherBars.ClosePrices[completedIndex];
                bool closeAligned = direction == "long" ? close > ema : close < ema;
                if (!RequireHigherTimeframeSlope)
                    return closeAligned;

                double previousEma = CalculateHigherTimeframeEma(
                    higherBars, completedIndex - 1);
                double emaSlope = ema - previousEma;
                bool slopeAligned = direction == "long"
                    ? emaSlope > 0
                    : emaSlope < 0;
                return closeAligned && slopeAligned;
            }
            catch (Exception error)
            {
                Print("Higher timeframe trend unavailable: {0}", error.Message);
                return false;
            }
        }

        private static int GetCompletedBarIndex(Bars bars, DateTime signalOpen)
        {
            // Locate the bar containing the signal candle's open, then use its predecessor.
            int first = 0;
            int end = bars.Count;
            while (first < end)
            {
                int middle = first + (end - first) / 2;
                if (bars.OpenTimes[middle] <= signalOpen)
                    first = middle + 1;
                else
                    end = middle;
            }
            return first - 2;
        }

        private double CalculateHigherTimeframeEma(Bars bars, int endIndex)
        {
            double sum = 0;
            for (int i = 0; i < HigherTimeframeEmaPeriod; i++)
                sum += bars.ClosePrices[i];

            double ema = sum / HigherTimeframeEmaPeriod;
            double alpha = 2.0 / (HigherTimeframeEmaPeriod + 1.0);
            for (int i = HigherTimeframeEmaPeriod; i <= endIndex; i++)
                ema = alpha * bars.ClosePrices[i] + (1.0 - alpha) * ema;
            return ema;
        }

        private bool IsSwingHigh(int pivotIndex)
        {
            double value = Bars.HighPrices[pivotIndex];
            for (int i = pivotIndex - SwingBars; i <= pivotIndex + SwingBars; i++)
            {
                if (i == pivotIndex)
                    continue;
                if (Bars.HighPrices[i] >= value)
                    return false;
            }
            return true;
        }

        private bool IsSwingLow(int pivotIndex)
        {
            double value = Bars.LowPrices[pivotIndex];
            for (int i = pivotIndex - SwingBars; i <= pivotIndex + SwingBars; i++)
            {
                if (i == pivotIndex)
                    continue;
                if (Bars.LowPrices[i] <= value)
                    return false;
            }
            return true;
        }

        private void Cancel(Setup setup, int index, string reason)
        {
            setup.Stage = SetupStage.Done;
            Print("{0} invalidated at {1}: {2}.", setup.SetupId, Bars.OpenTimes[index], reason);
        }

        private void SubmitSignal(Signal signal, int signalIndex)
        {
            string signalKey = signal.SetupId + ":" + signalIndex;
            if (!_submittedSignals.Add(signalKey))
            {
                Print("{0} skipped: duplicate signal processing.", signalKey);
                return;
            }
            if (!CanExecute)
            {
                Print("{0} logged only: order submission is disabled.", signalKey);
                return;
            }
            if (Symbol.PipSize <= 0 || Symbol.PipValue <= 0)
            {
                Print("{0} skipped: cTrader reports invalid pip specifications.", signalKey);
                return;
            }

            if (!IsBacktesting && (Positions.Any(p => p.SymbolName == SymbolName) ||
                PendingOrders.Any(o => o.SymbolName == SymbolName)))
            {
                Print("{0} skipped: existing symbol exposure.", signalKey);
                return;
            }
            var botPositions = Positions.FindAll(Label, SymbolName);
            if (ExitMethod == "opposite_signal")
            {
                foreach (var opposite in botPositions.Where(p =>
                    signal.Direction == "long" ? p.TradeType == TradeType.Sell : p.TradeType == TradeType.Buy))
                {
                    Print("{0} closing opposite position {1} before reversal.", signalKey, opposite.Id);
                    TradeResult close = ClosePosition(opposite);
                    if (!close.IsSuccessful)
                    {
                        Print("{0} cannot reverse; close of position {1} failed: {2}.",
                            signalKey, opposite.Id, close.Error);
                        return;
                    }
                    _positionEntryBars.Remove(opposite.Id);
                }
                botPositions = Positions.FindAll(Label, SymbolName);
            }

            double spreadPips = Symbol.Spread / Symbol.PipSize;
            if (spreadPips > MaximumSpreadPips)
            {
                Print("{0} skipped: spread {1:F2} pips exceeds cap {2:F2}.",
                    signalKey, spreadPips, MaximumSpreadPips);
                return;
            }
            if (BlockAfterDailyLoss && IsDailyLossLimitReached())
            {
                Print("{0} skipped: daily loss limit reached.", signalKey);
                return;
            }

            if (botPositions.Length >= MaximumPositions)
            {
                Print("{0} skipped: maximum concurrent positions ({1}) reached.",
                    signalKey, MaximumPositions);
                return;
            }

            double referenceEntry = signal.Direction == "long" ? Symbol.Ask : Symbol.Bid;
            double stopPrice;
            if (StopMethod == "swing_zone_buffer")
            {
                stopPrice = signal.Direction == "long"
                    ? signal.ZoneBottom - signal.Atr * StopBufferAtr
                    : signal.ZoneTop + signal.Atr * StopBufferAtr;
            }
            else
            {
                stopPrice = signal.Direction == "long"
                    ? referenceEntry - signal.Atr * AtrStopMultiplier
                    : referenceEntry + signal.Atr * AtrStopMultiplier;
            }
            double stopDistance = signal.Direction == "long"
                ? referenceEntry - stopPrice
                : stopPrice - referenceEntry;
            if (stopDistance <= Symbol.TickSize)
            {
                Print("{0} skipped: stop is not on the protective side of the current quote.", signalKey);
                return;
            }

            double riskBudget = Account.Equity * RiskPercent / 100.0;
            double stopPips = stopDistance / Symbol.PipSize;
            double estimatedRoundTripCostPips = spreadPips + 2.0 * EstimatedSlippagePips;
            double riskPerUnit = (stopPips + estimatedRoundTripCostPips) * Symbol.PipValue;
            double commissionPerUnit = 2.0 * referenceEntry *
                EstimatedCommissionPercentPerSide / 100.0;
            if (riskPerUnit <= 0 || double.IsNaN(riskPerUnit))
            {
                Print("{0} skipped: calculated per-unit risk is invalid.", signalKey);
                return;
            }

            double? targetPrice = signal.StructureTarget;
            double? structureTargetPips = null;
            if (targetPrice.HasValue)
            {
                double rewardPips = (signal.Direction == "long"
                    ? targetPrice.Value - referenceEntry
                    : referenceEntry - targetPrice.Value) / Symbol.PipSize;
                double netReward = (rewardPips - EstimatedSlippagePips - estimatedRoundTripCostPips)
                    * Symbol.PipValue
                    - commissionPerUnit;
                double adverseFillRisk = riskPerUnit + EstimatedSlippagePips * Symbol.PipValue
                    + commissionPerUnit;
                double netRewardRisk = netReward / adverseFillRisk;
                if (netRewardRisk < MinimumNetRewardRisk)
                {
                    Print("{0} skipped: net reward/risk {1:F2} is below {2:F2}.",
                        signalKey, netRewardRisk, MinimumNetRewardRisk);
                    return;
                }
                structureTargetPips = rewardPips;
            }

            double totalRiskPerUnit = riskPerUnit + commissionPerUnit;
            double rawVolume = riskBudget / totalRiskPerUnit;
            // NormalizeVolumeInUnits can clamp a sub-minimum request upward even with Down.
            if (!(riskBudget > 0 && totalRiskPerUnit > 0 && rawVolume >= Symbol.VolumeInUnitsMin)
                || double.IsInfinity(rawVolume))
            {
                Print("{0} skipped: raw volume {1} invalid or below minimum {2}, risk budget {3}.",
                    signalKey, rawVolume, Symbol.VolumeInUnitsMin, riskBudget);
                return;
            }
            double volume = Symbol.NormalizeVolumeInUnits(rawVolume, RoundingMode.Down);
            if (!(volume >= Symbol.VolumeInUnitsMin && volume <= Symbol.VolumeInUnitsMax &&
                volume <= rawVolume && volume * totalRiskPerUnit <= riskBudget))
            {
                Print("{0} skipped: normalized volume {1} violates broker limits or risk budget {2}.",
                    signalKey, volume, riskBudget);
                return;
            }

            TradeType tradeType = signal.Direction == "long" ? TradeType.Buy : TradeType.Sell;
            double stopLossPips = stopDistance / Symbol.PipSize;
            double? takeProfitPips = ExitMethod == "fixed_r"
                ? structureTargetPips ?? TargetR * stopLossPips
                : null;
            Print(
                "{0} order attempt: {1}, volume={2}, reference={3}, stop={4}, risk budget={5} {6}.",
                signalKey, tradeType, volume, referenceEntry, stopPrice, riskBudget, Account.Asset.Name);
            if (!CanExecute)
                return;
            TradeResult order = targetPrice.HasValue || !IsBacktesting
                ? ExecuteMarketRangeOrder(tradeType, SymbolName, volume, EstimatedSlippagePips,
                    referenceEntry, Label, stopLossPips, takeProfitPips, signalKey)
                : ExecuteMarketOrder(tradeType, SymbolName, volume, Label, stopLossPips,
                    takeProfitPips, signalKey);
            if (!order.IsSuccessful || order.Position == null)
            {
                Print("{0} order rejected by cTrader: {1}.", signalKey, order.Error);
                return;
            }

            Position position = order.Position;
            _positionEntryBars[position.Id] = signalIndex + 1;
            if (StopMethod == "atr")
            {
                stopPrice = tradeType == TradeType.Buy
                    ? position.EntryPrice - signal.Atr * AtrStopMultiplier
                    : position.EntryPrice + signal.Atr * AtrStopMultiplier;
            }
            double actualRisk = Math.Abs(position.EntryPrice - stopPrice);
            if ((tradeType == TradeType.Buy && stopPrice >= position.EntryPrice) ||
                (tradeType == TradeType.Sell && stopPrice <= position.EntryPrice) ||
                actualRisk <= Symbol.TickSize)
            {
                Print("{0} fill invalidated structural stop; closing position {1}.",
                    signalKey, position.Id);
                if (CloseAndCheck(position, "invalid_stop_after_fill"))
                    _positionEntryBars.Remove(position.Id);
                return;
            }

            TradeResult stopResult = position.ModifyStopLossPrice(stopPrice);
            if (!stopResult.IsSuccessful)
            {
                Print("{0} failed to attach stop loss; closing position {1}: {2}.",
                    signalKey, position.Id, stopResult.Error);
                if (CloseAndCheck(position, "stop_attachment_failed"))
                    _positionEntryBars.Remove(position.Id);
                return;
            }

            if (targetPrice.HasValue &&
                (tradeType == TradeType.Buy ? targetPrice.Value <= position.EntryPrice
                    : targetPrice.Value >= position.EntryPrice))
            {
                Print("{0} fill crossed the structure target; closing position {1}.",
                    signalKey, position.Id);
                if (CloseAndCheck(position, "invalid_target_after_fill"))
                    _positionEntryBars.Remove(position.Id);
                return;
            }

            if (ExitMethod == "fixed_r")
            {
                targetPrice = targetPrice ?? (tradeType == TradeType.Buy
                    ? position.EntryPrice + TargetR * actualRisk
                    : position.EntryPrice - TargetR * actualRisk);
                TradeResult targetResult = position.ModifyTakeProfitPrice(targetPrice.Value);
                if (!targetResult.IsSuccessful)
                {
                    Print("{0} failed to attach take profit; closing position {1}: {2}.",
                        signalKey, position.Id, targetResult.Error);
                    if (CloseAndCheck(position, "target_attachment_failed"))
                        _positionEntryBars.Remove(position.Id);
                    return;
                }
            }

            if (LogTradeExcursions && Positions.Any(openPosition => openPosition.Id == position.Id))
            {
                var excursion = new TradeExcursion(
                    signalKey, position.TradeType, position.EntryPrice,
                    position.StopLoss ?? stopPrice);
                excursion.Observe(Symbol.Bid, Symbol.Ask);
                _tradeExcursions[position.Id] = excursion;
            }

            DrawEntryParameters(position, signalIndex, stopPrice, targetPrice);

            Print(
                "{0} position opened successfully: id={1}, entry={2}, stop={3}, target={4}, " +
                "volume={5}, stop distance={6} pips.",
                signalKey, position.Id, position.EntryPrice, stopPrice,
                targetPrice.HasValue ? targetPrice.Value.ToString() : "opposite_signal",
                position.VolumeInUnits, actualRisk / Symbol.PipSize);
        }

        private bool IsDailyLossLimitReached()
        {
            DateTime utcDate = Server.Time.Date;
            if (utcDate != _currentUtcDate)
            {
                _currentUtcDate = utcDate;
                _dayStartEquity = Account.Equity;
                _dailyLossBlocked = false;
                Print("UTC trading day changed; daily equity reference reset to {0}.", _dayStartEquity);
            }

            if (_dailyLossBlocked)
                return true;

            double lossLimit = _dayStartEquity * MaximumDailyLossPercent / 100.0;
            if (_dayStartEquity - Account.Equity >= lossLimit)
            {
                _dailyLossBlocked = true;
                Print("Daily loss threshold reached. New entries are blocked; open positions are not force-closed.");
            }
            return _dailyLossBlocked;
        }

        private void ManageTimeStops(int index)
        {
            var positions = Positions.FindAll(Label, SymbolName);
            var openIds = new HashSet<int>(positions.Select(position => position.Id));
            foreach (int positionId in _positionEntryBars.Keys.Where(id => !openIds.Contains(id)).ToArray())
                _positionEntryBars.Remove(positionId);

            foreach (var position in positions)
            {
                int entryIndex;
                if (!_positionEntryBars.TryGetValue(position.Id, out entryIndex))
                    continue;
                if (index - entryIndex + 1 < MaximumHoldBars)
                    continue;
                Print("Time stop reached for position {0} at bar {1}; requesting market close.",
                    position.Id, Bars.OpenTimes[index]);
                if (CloseAndCheck(position, "time_stop"))
                    _positionEntryBars.Remove(position.Id);
            }
        }

        private void DrawEntryParameters(
            Position position,
            int signalIndex,
            double stopPrice,
            double? targetPrice)
        {
            if (!Chart.IsVisible)
                return;

            try
            {
                int entryIndex = signalIndex + 1;
                if (entryIndex >= Bars.Count)
                    return;

                DateTime entryTime = Bars.OpenTimes[entryIndex];
                string objectName = "SRR_ENTRY_" + position.Id;
                DateTime lineEnd = entryTime.AddHours(4);
                Chart.DrawTrendLine(objectName + "_Entry", entryTime, position.EntryPrice,
                    lineEnd, position.EntryPrice, Color.DodgerBlue).IsLocked = true;
                Chart.DrawTrendLine(objectName + "_Stop", entryTime, stopPrice,
                    lineEnd, stopPrice, Color.Red).IsLocked = true;
                if (targetPrice.HasValue)
                {
                    double target = targetPrice.Value;
                    Chart.DrawTrendLine(objectName + "_Target", entryTime, target,
                        lineEnd, target, Color.Green).IsLocked = true;
                }
                Chart.DrawText(objectName + "_Volume", position.VolumeInUnits + " units",
                    entryTime, position.EntryPrice, Color.DodgerBlue).IsLocked = true;
                Print("Entry parameters drawn on chart for position {0}.", position.Id);
            }
            catch (Exception error)
            {
                Print(
                    "Entry parameter drawing failed for position {0}; trade processing continues: {1}",
                    position.Id, error.Message);
            }
        }

        private bool CloseAndCheck(Position position, string reason)
        {
            TradeResult close = ClosePosition(position);
            if (close.IsSuccessful)
            {
                Print("Position {0} closed ({1}).", position.Id, reason);
                return true;
            }
            else
            {
                Print("Close request failed for position {0} ({1}): {2}.",
                    position.Id, reason, close.Error);
                return false;
            }
        }

        protected override void OnStop()
        {
            Positions.Opened -= OnPositionOpened;
            Positions.Closed -= OnPositionClosed;
            foreach (var tracked in _tradeExcursions)
                PrintTradeExcursion(tracked.Key, tracked.Value, "open_at_test_end");

            Print("Research cBot stopped. It does not submit orders unless Allow order submission is enabled.");
        }

        private void OnPositionOpened(PositionOpenedEventArgs args)
        {
            Position position = args.Position;
            if (position.Label != Label || position.SymbolName != SymbolName)
                return;

            CaptureChartshot(position, "ENTRY");
        }

        private void OnPositionClosed(PositionClosedEventArgs args)
        {
            Position position = args.Position;
            if (position.Label != Label || position.SymbolName != SymbolName)
                return;

            _positionEntryBars.Remove(position.Id);
            if (_tradeExcursions.TryGetValue(position.Id, out TradeExcursion excursion))
            {
                _tradeExcursions.Remove(position.Id);
                PrintTradeExcursion(position.Id, excursion, args.Reason.ToString());
            }
            CaptureChartshot(position, "EXIT");
        }

        private void PrintTradeExcursion(int positionId, TradeExcursion excursion, string status)
        {
            var trade = History.LastOrDefault(item => item.PositionId == positionId);
            Print(
                "Trade excursion setup={0}, position={1}, status={2}, best={3:F3}R, " +
                "worst={4:F3}R, exit={5}, net={6}.",
                excursion.SetupId, positionId, status,
                excursion.BestR, excursion.WorstR,
                trade?.ClosingPrice.ToString(CultureInfo.InvariantCulture) ?? "unavailable",
                trade?.NetProfit.ToString(CultureInfo.InvariantCulture) ?? "unavailable");
        }

        private void CaptureChartshot(Position position, string eventType)
        {
            if (!CaptureChartshots)
                return;

            try
            {
                bool backtesting = IsBacktesting;
                bool chartVisible = Chart.IsVisible;
                if (backtesting && !chartVisible)
                {
                    Print(
                        "Chartshot skipped for {0} position {1}: chart is not visible in backtesting mode.",
                        eventType, position.Id);
                    return;
                }

                if (!chartVisible)
                {
                    Print("Chartshot skipped for {0} position {1}: chart is not visible.",
                        eventType, position.Id);
                    return;
                }

                byte[] image = Chart.TakeChartshot();
                if (image == null || image.Length == 0)
                {
                    Print("Chartshot unavailable for {0} position {1}.", eventType, position.Id);
                    return;
                }

                string chartFolder = SanitizePathPart(SymbolName) + "_" +
                    SanitizePathPart(Bars.TimeFrame.ToString());
                string directory = Path.Combine("Chartshots", chartFolder);
                Directory.CreateDirectory(directory);

                string timestamp = TimeInUtc.ToString("yyyyMMdd_HHmmss_fff", CultureInfo.InvariantCulture);
                string fileName = string.Format(
                    CultureInfo.InvariantCulture,
                    "{0}_{1}_{2}_{3}.png",
                    timestamp,
                    eventType,
                    position.Id,
                    position.TradeType);
                string path = Path.Combine(directory, fileName);
                System.IO.File.WriteAllBytes(path, image);
                Print("Chartshot saved: {0}", path);
            }
            catch (InvalidOperationException error)
            {
                Print(
                    "Chartshot unavailable for {0} position {1} (backtesting={2}): {3}",
                    eventType, position.Id, IsBacktesting, error.Message);
            }
            catch (Exception error)
            {
                Print(
                    "Chartshot failed for {0} position {1}; trade processing continues: {2}",
                    eventType, position.Id, error.Message);
            }
        }

        private static string SanitizePathPart(string value)
        {
            foreach (char invalidCharacter in Path.GetInvalidFileNameChars())
                value = value.Replace(invalidCharacter, '_');
            return value;
        }

        private sealed class Pivot
        {
            public Pivot(string kind, int index, int confirmedAt, double price)
            {
                Kind = kind;
                Index = index;
                ConfirmedAt = confirmedAt;
                Price = price;
            }

            public string Kind { get; }
            public int Index { get; }
            public int ConfirmedAt { get; }
            public double Price { get; }
        }

        private sealed class Breakout
        {
            public Breakout(string direction, double level, int index)
            {
                Direction = direction;
                Level = level;
                Index = index;
            }

            public string Id => "BR-" + Index;
            public string Direction { get; }
            public double Level { get; }
            public int Index { get; }
        }

        private enum SetupStage
        {
            Pullback,
            Bounce,
            Retest,
            Confirmation,
            Done
        }

        private sealed class Setup
        {
            public string SetupId { get; set; }
            public string Direction { get; set; }
            public SetupStage Stage { get; set; }
            public int SwingIndex { get; set; }
            public int SwingConfirmedAt { get; set; }
            public int LastProcessedIndex { get; set; }
            public int PullbackCount { get; set; }
            public int PullbackQualifiedAt { get; set; } = -1;
            public int BounceIndex { get; set; } = -1;
            public int BounceConfirmedAt { get; set; } = -1;
            public double ZoneBottom { get; set; }
            public double ZoneTop { get; set; }
            public int ZoneActiveFrom { get; set; } = -1;
            public bool RetestSeen { get; set; }
            public int FirstRetestIndex { get; set; } = -1;
            public int LastSignalIndex { get; set; } = -1;
        }

        private sealed class TradeExcursion
        {
            private readonly TradeType _direction;
            private readonly double _entryPrice;
            private readonly double _initialRisk;

            public TradeExcursion(string setupId, TradeType direction, double entryPrice, double stopPrice)
            {
                SetupId = setupId;
                _direction = direction;
                _entryPrice = entryPrice;
                _initialRisk = Math.Abs(entryPrice - stopPrice);
            }

            public string SetupId { get; }
            public double BestR { get; private set; }
            public double WorstR { get; private set; }

            public void Observe(double bid, double ask)
            {
                if (_initialRisk <= 0 || bid <= 0 || ask <= 0)
                    return;

                double move = _direction == TradeType.Buy ? bid - _entryPrice : _entryPrice - ask;
                double moveR = move / _initialRisk;
                BestR = Math.Max(BestR, moveR);
                WorstR = Math.Min(WorstR, moveR);
            }
        }

        private sealed class Signal
        {
            public string SetupId { get; set; }
            public string Direction { get; set; }
            public int SignalIndex { get; set; }
            public double ZoneBottom { get; set; }
            public double ZoneTop { get; set; }
            public double Atr { get; set; }
            public double? StructureTarget { get; set; }
            public double Ema { get; set; }
            public DateTime SignalTime { get; set; }
        }
    }
}
