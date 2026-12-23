/** A price in the display font, whose tight spacing would otherwise join the rupee sign to the first digit. */
export function BigPrice({ text }: { text: string }) {
  return (
    <>
      <span className="mr-[0.07em]">{text.slice(0, 1)}</span>
      {text.slice(1)}
    </>
  );
}
