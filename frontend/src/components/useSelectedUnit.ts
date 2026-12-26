import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type HTMLAttributes,
  type KeyboardEvent,
} from "react";

type RowProps = HTMLAttributes<HTMLTableRowElement> & { "data-unit": string };

/**
 * One selected spatial unit shared by the maps and the table of a results page (#267). `unit` is
 * "" for none. A selection made on a map also scrolls the unit's table row into view; `rowProps`
 * makes a row select its unit by click, Enter or Space, with the arrow keys between rows.
 */
export function useSelectedUnit() {
  const [unit, setUnit] = useState("");
  // Counts the selections made on a map, so that clicking the same unit again scrolls again.
  const [mapClicks, setMapClicks] = useState(0);
  const tableRef = useRef<HTMLTableElement | null>(null);
  const current = useRef(unit);

  useEffect(() => {
    current.current = unit;
  }, [unit]);

  useEffect(() => {
    if (mapClicks === 0) return;
    const rows = tableRef.current?.querySelectorAll<HTMLTableRowElement>("tr[data-unit]") ?? [];
    [...rows]
      .find((r) => r.dataset.unit === current.current)
      ?.scrollIntoView({ block: "center", inline: "nearest" });
  }, [mapClicks]);

  const selectOnMap = useCallback((id: string) => {
    setUnit(id);
    setMapClicks((n) => n + 1);
  }, []);

  const rowProps = (id: string): RowProps => ({
    "data-unit": id,
    className: "selectable-row",
    tabIndex: 0,
    "aria-selected": id === unit,
    onClick: () => {
      setUnit(id);
    },
    onKeyDown: (e: KeyboardEvent<HTMLTableRowElement>) => {
      const row = e.currentTarget;
      if (e.key === "Enter" || e.key === " ") {
        setUnit(id);
      } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        const next = e.key === "ArrowDown" ? row.nextElementSibling : row.previousElementSibling;
        if (next instanceof HTMLElement) next.focus();
      } else {
        return;
      }
      // Space and the arrows would also scroll the page.
      e.preventDefault();
    },
  });

  return { unit, setUnit, selectOnMap, tableRef, rowProps };
}
