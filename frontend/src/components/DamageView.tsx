import { Badge } from "./ui";
import { num } from "../format";

// Draws the detection boxes over the photo. bbox = [x, y, width, height], normalised 0-1, origin top-left.
export default function DamageView({ src, image, priced, fileName }: { src: string; image: any; priced: boolean; fileName?: string }) {
  const detections: any[] = Array.isArray(image?.detections) ? image.detections : [];
  const flags: string[] = Array.isArray(image?.qualityFlags) ? image.qualityFlags : [];
  return (
    <div className="damage-photo">
      <div className="boxwrap">
        <img src={src} alt="car photo with detected damage" />
        {detections.map((d, i) =>
          Array.isArray(d.bbox) ? (
            <div key={i} className="box" style={{ left: `${d.bbox[0] * 100}%`, top: `${d.bbox[1] * 100}%`, width: `${d.bbox[2] * 100}%`, height: `${d.bbox[3] * 100}%` }}>
              <span className="boxnum">{i + 1} {String(d.label).replace("_", " ")}</span>
            </div>
          ) : null,
        )}
      </div>
      <div className="damage-side">
        <div className="row-wrap">
          {fileName && <Badge>file: {fileName}</Badge>}
          {priced ? <Badge kind="info">Repair costs priced from this photo</Badge> : <Badge>Not used for pricing</Badge>}
          {flags.map((f) => <Badge key={f} kind="warn">photo quality: {f}</Badge>)}
          <Badge>photo confidence {num(image?.confidence)}</Badge>
        </div>
        {detections.length === 0 ? (
          <p className="muted">No damage found in this photo. The detector misses about four in ten damage boxes, so this is weak evidence.</p>
        ) : (
          <div className="table-wrap"><table>
            <thead><tr><th>#</th><th>Damage</th><th>Severity</th><th>Score</th><th>Area</th></tr></thead>
            <tbody>
              {detections.map((d, i) => (
                <tr key={i}><td>{i + 1}</td><td>{String(d.label).replace("_", " ")}</td><td>{d.severity}</td><td>{num(d.score)}</td><td>{num(d.areaRatio, 3)}</td></tr>
              ))}
            </tbody>
          </table></div>
        )}
      </div>
    </div>
  );
}
