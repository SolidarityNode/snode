interface Item {
  colour?: string;
  pattern?: "hatch" | "dots";
  outline?: string;
  dashed?: boolean;
  /** A line (the road network) or a dot (a facility) instead of a filled box. */
  shape?: "line" | "dot";
  /** A wider line under a `line`, as the dark casing under the yellow route on the map. */
  casing?: string;
  /** A `line` drawn as rungs, as a flight of steps on the map (#63). */
  steps?: boolean;
  /** The dash pattern of a `line`, as on the map (for example the zone types, #208). */
  dash?: string;
  label: string;
}

/** Map legend: every symbol is also explained in words. */
export function Legend({ title, items }: { title: string; items: Item[] }) {
  return (
    <figure className="legend">
      <figcaption>{title}</figcaption>
      <ul>
        {items.map((item) => (
          <li key={item.label}>
            <svg width="22" height="14" aria-hidden="true">
              {item.shape === "line" && item.casing && (
                <line x1="1" y1="7" x2="21" y2="7" stroke={item.casing} strokeWidth={6} />
              )}
              {item.shape === "line" && (
                <line
                  x1="1"
                  y1="7"
                  x2="21"
                  y2="7"
                  stroke={item.colour}
                  strokeWidth={
                    item.steps
                      ? 6
                      : item.casing || item.dash !== undefined
                        ? 3
                        : item.dashed
                          ? 3
                          : 2
                  }
                  strokeDasharray={
                    item.steps ? "2 3" : (item.dash ?? (item.dashed ? "4 3" : undefined))
                  }
                />
              )}
              {item.shape === "dot" && (
                <circle
                  cx="11"
                  cy="7"
                  r="5"
                  fill={item.colour ?? "none"}
                  stroke={item.outline ?? "currentColor"}
                  strokeWidth="2"
                  strokeDasharray={item.dashed ? "2 2" : undefined}
                />
              )}
              {!item.shape && (
                <rect
                  x="1"
                  y="1"
                  width="20"
                  height="12"
                  fill={item.pattern ? `url(#sn-${item.pattern})` : (item.colour ?? "none")}
                  stroke={item.outline ?? "currentColor"}
                  strokeWidth={item.outline ? 3 : 1}
                  strokeDasharray={item.dashed ? "4 2" : undefined}
                />
              )}
            </svg>
            {item.label}
          </li>
        ))}
      </ul>
    </figure>
  );
}
