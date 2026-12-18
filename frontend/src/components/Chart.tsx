import { amount, dateTime } from "../lib/format";

interface Pt { final: number; currency: string; recorded_at: number }

/** Step chart of recorded prices. Prices only change at the recorded points, so it is drawn as steps. */
export default function Chart({ points }: { points: Pt[] }) {
  const cur = points[points.length - 1].currency;
  const pts = points.filter((p) => p.currency === cur);
  const W = 640, H = 200, L = 8, R = 8, T = 14, B = 26;
  const t0 = pts[0].recorded_at, t1 = Math.max(Date.now() / 1000, pts[pts.length - 1].recorded_at);
  const lo = Math.min(...pts.map((p) => p.final)), hi = Math.max(...pts.map((p) => p.final));
  const pad = (hi - lo) * 0.15 || hi * 0.1 || 1;
  const x = (t: number) => L + ((t - t0) / Math.max(1, t1 - t0)) * (W - L - R);
  const y = (v: number) => T + (1 - (v - (lo - pad)) / (hi + pad - (lo - pad))) * (H - T - B);
  let d = `M${x(pts[0].recorded_at)},${y(pts[0].final)}`;
  for (let i = 1; i < pts.length; i++) d += ` H${x(pts[i].recorded_at)} V${y(pts[i].final)}`;
  d += ` H${x(t1)}`;
  const minP = pts.reduce((a, b) => (b.final < a.final ? b : a));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto" role="img" aria-label={`Price history, lowest ${amount(lo / 100, cur)}, highest ${amount(hi / 100, cur)}`}>
      {[lo, hi].map((v) => (
        <g key={v}><line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke="#222d42" strokeDasharray="3 4" />
          <text x={W - R} y={y(v) - 4} textAnchor="end" fontSize="11" fill="#7686a0">{amount(v / 100, cur)}</text></g>
      ))}
      <path d={d} fill="none" stroke="#2f7bff" strokeWidth="2.2" strokeLinejoin="round" />
      {pts.map((p) => <circle key={p.recorded_at} cx={x(p.recorded_at)} cy={y(p.final)} r="3" fill="#111827" stroke="#2f7bff" strokeWidth="2"><title>{`${amount(p.final / 100, cur)} · ${dateTime(p.recorded_at)}`}</title></circle>)}
      <circle cx={x(minP.recorded_at)} cy={y(minP.final)} r="4.5" fill="#3dff8b"><title>{`Lowest tracked: ${amount(minP.final / 100, cur)}`}</title></circle>
      <text x={L} y={H - 6} fontSize="11" fill="#7686a0">{new Date(t0 * 1000).toLocaleDateString()}</text>
      <text x={W - R} y={H - 6} textAnchor="end" fontSize="11" fill="#7686a0">Now</text>
    </svg>
  );
}
