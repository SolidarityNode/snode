/** A municipality as people read it: `M-A · Municipality A`, or the code alone (UAT 02, A11). */
export function municipalityLabel(id: string, name: string | null | undefined): string {
  return name && name !== id ? `${id} · ${name}` : id;
}
