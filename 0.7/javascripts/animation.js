// Home animation: a chip jumps to its beat, and a click anywhere else opens the
// docs page of the beat on screen. The README's copies are images, so this only
// runs where the SVG is inlined.
document.addEventListener('DOMContentLoaded', () => {
  const svg = document.querySelector('.pg-anim-svg');
  if (!svg) return;
  const loopMs = Number(svg.dataset.loop) * 1000;
  const chips = [...svg.querySelectorAll('.pg-anim-chip-btn')];
  const startMs = (chip) => Number(chip.dataset.start) * 1000;
  const animations = () => svg.getAnimations({ subtree: true });

  const jumpTo = (chip) => {
    for (const animation of animations()) animation.currentTime = startMs(chip);
  };
  // Under reduced motion nothing animates and the still shows the Report beat.
  const beatOnScreen = () => {
    const [first] = animations();
    if (!first) return chips.find((chip) => chip.getAttribute('aria-label') === 'Show Report');
    const elapsed = Number(first.currentTime) % loopMs;
    return chips.filter((chip) => startMs(chip) <= elapsed).at(-1);
  };

  svg.addEventListener('click', (event) => {
    const chip = event.target.closest('.pg-anim-chip-btn');
    if (chip) jumpTo(chip);
    else window.location.href = beatOnScreen().dataset.href;
  });
  for (const chip of chips) {
    chip.addEventListener('keydown', (event) => {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      event.preventDefault();
      jumpTo(chip);
    });
  }
});
