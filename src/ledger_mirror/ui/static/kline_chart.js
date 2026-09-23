// Page 3's K-line chart (53B S-3). Draws what Python computed and wrote into #kline-data; asks for nothing
// and sends nothing back. Needs window.LightweightCharts (the vendored 5.2.1 standalone build, inlined before this).
(function () {
  "use strict";
  var spec = JSON.parse(document.getElementById("kline-data").textContent);
  var LC = window.LightweightCharts;
  var box = document.getElementById("kline");
  var chart = LC.createChart(box, {
    autoSize: true,
    layout: {
      background: { type: "solid", color: spec.colors.background },
      textColor: spec.colors.text,
      fontFamily: spec.font,
      fontSize: 11,
      attributionLogo: true, // TradingView's licence asks for the logo; it stays on
    },
    grid: { vertLines: { color: spec.colors.grid }, horzLines: { color: spec.colors.grid } },
    rightPriceScale: { borderColor: spec.colors.border },
    timeScale: { borderColor: spec.colors.border, timeVisible: spec.intraday, secondsVisible: false, rightOffset: 3 },
    crosshair: { mode: LC.CrosshairMode.Normal },
    localization: { locale: spec.locale, dateFormat: "yyyy-MM-dd" },
    handleScroll: true,
    handleScale: true,
  });
  var series = chart.addSeries(LC.CandlestickSeries, {
    upColor: spec.colors.up,
    downColor: spec.colors.down,
    borderUpColor: spec.colors.upEdge,
    borderDownColor: spec.colors.downEdge,
    wickUpColor: spec.colors.upEdge,
    wickDownColor: spec.colors.downEdge,
    priceLineVisible: false,
    priceFormat: { type: "price", precision: spec.precision, minMove: spec.minMove },
  });
  series.setData(spec.candles);
  LC.createSeriesMarkers(series, spec.marks);
  if (spec.priceLine !== null) {
    series.createPriceLine({
      price: spec.priceLine.price,
      color: spec.priceLine.color,
      lineWidth: 1,
      lineStyle: LC.LineStyle.Dashed,
      axisLabelVisible: true,
      title: "",
    });
  }
  chart.timeScale().fitContent();
})();
