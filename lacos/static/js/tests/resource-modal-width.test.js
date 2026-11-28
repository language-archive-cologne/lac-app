/**
 * Tests for the viewer-type-aware width of the resource modal card.
 */

/* eslint-env jest */

import { applyResourceModalWidth } from '../src/resource-modal-width.js';

function makeCard() {
  const card = document.createElement('div');
  card.classList.add('lg:max-w-5xl');
  return card;
}

describe('applyResourceModalWidth', () => {
  test('widens the card for ELAN content', () => {
    const card = makeCard();

    applyResourceModalWidth(card, 'elan');

    expect(card.classList.contains('lg:max-w-7xl')).toBe(true);
    expect(card.classList.contains('lg:max-w-5xl')).toBe(false);
  });

  test('widens the card for audio content', () => {
    const card = makeCard();

    applyResourceModalWidth(card, 'audio');

    expect(card.classList.contains('lg:max-w-7xl')).toBe(true);
    expect(card.classList.contains('lg:max-w-5xl')).toBe(false);
  });

  test('keeps the default width for compact content types', () => {
    for (const viewerType of ['image', 'video', 'pdf', 'markdown', 'xml']) {
      const card = makeCard();

      applyResourceModalWidth(card, viewerType);

      expect(card.classList.contains('lg:max-w-5xl')).toBe(true);
      expect(card.classList.contains('lg:max-w-7xl')).toBe(false);
    }
  });

  test('restores the default width for an unknown or missing viewer type', () => {
    for (const viewerType of [undefined, null, '']) {
      const card = makeCard();

      applyResourceModalWidth(card, viewerType);

      expect(card.classList.contains('lg:max-w-5xl')).toBe(true);
      expect(card.classList.contains('lg:max-w-7xl')).toBe(false);
    }
  });

  test('does not stack width classes across consecutive opens', () => {
    const card = makeCard();

    applyResourceModalWidth(card, 'elan');
    applyResourceModalWidth(card, 'image');

    expect(card.classList.contains('lg:max-w-7xl')).toBe(false);
    expect(card.classList.contains('lg:max-w-5xl')).toBe(true);
  });

  test('tolerates a missing card', () => {
    expect(() => applyResourceModalWidth(null, 'elan')).not.toThrow();
  });
});
