// Render Vega-Lite specs (<base>.vl.json) to SVG (<base>.svg). Used by preview_pbip.py.
import * as vl from 'vega-lite'; import * as vega from 'vega'; import fs from 'fs';
for (const base of process.argv.slice(2)) {
  const s = JSON.parse(fs.readFileSync(base + '.vl.json'));
  const view = new vega.View(vega.parse(vl.compile(s).spec), { renderer: 'none' });
  fs.writeFileSync(base + '.svg', await view.toSVG());
}
console.log('rendered', process.argv.length - 2, 'Deneb specs');
