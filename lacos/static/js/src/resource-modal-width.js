/**
 * Viewer-type-aware width for the resource modal card.
 *
 * The card markup ships with the compact default (`lg:max-w-5xl`). Wide
 * content needs more room: the ELAN viewer lays out one table column per
 * tier, and the waveform/spectrogram player benefits from a longer zoom
 * window. This module swaps the card to `lg:max-w-7xl` whenever the
 * swapped-in content declares `data-viewer-type="elan"` or `"audio"`, and
 * restores the default for every other type.
 *
 * Plain ES module — self-initialises on DOMContentLoaded, then re-applies
 * on `showResourceModal` and on `htmx:afterSwap` (modal), mirroring
 * elan-segment-select.js.
 */

const DEFAULT_WIDTH_CLASS = 'lg:max-w-5xl';
const WIDE_WIDTH_CLASS = 'lg:max-w-7xl';
const WIDE_VIEWER_TYPES = new Set(['elan', 'audio']);

/**
 * Apply the width class matching one viewer type.
 *
 * Idempotent: removes both candidate classes first, so consecutive opens
 * cannot stack them. An unknown or missing viewer type restores the
 * default width.
 *
 * @param {HTMLElement|null} card
 * @param {string|undefined} viewerType
 */
export function applyResourceModalWidth(card, viewerType) {
  if (!card) return;
  card.classList.remove(DEFAULT_WIDTH_CLASS, WIDE_WIDTH_CLASS);
  card.classList.add(
    WIDE_VIEWER_TYPES.has(viewerType) ? WIDE_WIDTH_CLASS : DEFAULT_WIDTH_CLASS,
  );
}

// ─── Self-initialisation (browser only) ────────────────────────────────────

function currentViewerType(modal) {
  return modal.querySelector('[data-viewer-type]')?.dataset.viewerType;
}

if (typeof document !== 'undefined') {
  document.addEventListener('DOMContentLoaded', () => {
    const modal = document.getElementById('resource-modal');
    const card = document.getElementById('resource-modal-card');
    if (!modal || !card) return;

    const sync = () => applyResourceModalWidth(card, currentViewerType(modal));

    document.addEventListener('showResourceModal', sync);
    document.addEventListener('htmx:afterSwap', (event) => {
      const target = event.detail && event.detail.target;
      if (target && target.id === 'resource-modal-content') {
        sync();
      }
    });
  });
}
