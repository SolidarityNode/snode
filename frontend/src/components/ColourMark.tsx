/** A small square in a map colour, next to a value in a table: the table follows the map (#252). */
export function ColourMark({ colour }: { colour: string }) {
  return <span className="colour-mark" style={{ background: colour }} aria-hidden="true" />;
}
