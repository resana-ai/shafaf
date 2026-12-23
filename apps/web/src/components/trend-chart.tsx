import { millions, seasonLabel } from "@/lib/format";

interface Point {
  year: number;
  season: number;
  p50: number | null;
}

/** A small line chart in plain SVG (server-rendered). Gaps stay gaps (no interpolation) and a data table follows. */
export function TrendChart({
  real,
  nominal,
  locale,
  labels,
}: {
  real: Point[];
  nominal: Point[];
  locale: "fa" | "en";
  labels: { caption: string; real: string; nominal: string; gap: string; basis: string; table: string };
}) {
  const all = [...real, ...nominal].map((p) => p.p50).filter((v): v is number => v !== null);
  const width = 640;
  const height = 220;
  const pad = { l: 8, r: 8, t: 14, b: 26 };
  const count = Math.max(real.length, nominal.length, 2);
  const min = all.length ? Math.min(...all) * 0.92 : 0;
  const max = all.length ? Math.max(...all) * 1.04 : 1;
  const x = (i: number) => pad.l + (i * (width - pad.l - pad.r)) / (count - 1);
  const y = (v: number) => height - pad.b - ((v - min) / (max - min || 1)) * (height - pad.t - pad.b);
  const path = (points: Point[]) => {
    let d = "";
    let open = false;
    points.forEach((p, i) => {
      if (p.p50 === null) {
        open = false;
        return;
      }
      d += `${open ? "L" : "M"}${x(i).toFixed(1)} ${y(p.p50).toFixed(1)} `;
      open = true;
    });
    return d.trim();
  };
  return (
    <div className="space-y-3">
      <figure className="chart-visual m-0">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label={labels.caption}
          className="h-auto w-full text-fg"
          style={{ direction: "ltr" }}
        >
          <title>{labels.caption}</title>
          <line
            x1={pad.l}
            x2={width - pad.r}
            y1={height - pad.b}
            y2={height - pad.b}
            stroke="currentColor"
            strokeOpacity={0.2}
          />
          <path
            d={path(nominal)}
            fill="none"
            stroke="currentColor"
            strokeOpacity={0.45}
            strokeWidth={2}
            strokeDasharray="5 4"
          />
          <path d={path(real)} fill="none" stroke="var(--color-brand, #2563eb)" strokeWidth={2.5} />
          {real.map((p, i) =>
            p.p50 === null ? null : (
              <circle key={`${p.year}-${p.season}`} cx={x(i)} cy={y(p.p50)} r={3} fill="var(--color-brand, #2563eb)" />
            ),
          )}
          {real.map((p, i) =>
            i % 2 === (real.length - 1) % 2 ? (
              <text
                key={`t${p.year}-${p.season}`}
                x={x(i)}
                y={height - 8}
                fontSize={11}
                textAnchor={i === 0 ? "start" : i === real.length - 1 ? "end" : "middle"}
                fill="currentColor"
                fillOpacity={0.7}
              >
                {seasonLabel(p.year, p.season, locale)}
              </text>
            ) : null,
          )}
        </svg>
        <figcaption className="mt-1 flex flex-wrap gap-4 text-xs text-muted">
          <span className="inline-flex items-center gap-1.5">
            <i className="inline-block h-0.5 w-5 bg-[var(--color-brand,#2563eb)]" />
            {labels.real}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <i className="inline-block h-0.5 w-5 border-t-2 border-dashed border-current opacity-60" />
            {labels.nominal}
          </span>
        </figcaption>
      </figure>
      <details open className="text-sm">
        <summary className="cursor-pointer text-muted">{labels.table}</summary>
        <table className="mt-2 w-full text-start text-sm">
          <caption className="sr-only">{labels.caption}</caption>
          <thead>
            <tr className="text-muted">
              <th scope="col" className="py-1 text-start font-medium">
                {labels.basis}
              </th>
              <th scope="col" className="py-1 text-start font-medium">
                {labels.real}
              </th>
              <th scope="col" className="py-1 text-start font-medium">
                {labels.nominal}
              </th>
            </tr>
          </thead>
          <tbody>
            {real.map((p, i) => (
              <tr key={`${p.year}-${p.season}`} className="border-t border-border/60">
                <th scope="row" className="py-1 text-start font-normal">
                  {seasonLabel(p.year, p.season, locale)}
                </th>
                <td className="py-1 tabular-nums">{p.p50 === null ? labels.gap : `${millions(p.p50, locale)}`}</td>
                <td className="py-1 tabular-nums">
                  {nominal[i]?.p50 == null ? labels.gap : millions(nominal[i]?.p50, locale)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}
