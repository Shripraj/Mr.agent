import createPlotlyComponent from 'react-plotly.js/factory'
import Plotly from 'plotly.js-basic-dist-min'
const Plot = createPlotlyComponent(Plotly)
export default function Chart({ figure, height = 300 }) {
  if (!figure) return null
  return <Plot data={figure.data} layout={{ ...figure.layout, autosize: true, height, margin: { l: 70, r: 20, t: 40, b: 50 } }} config={{ responsive: true, displaylogo: false }} style={{ width: '100%' }} useResizeHandler />
}
