/* eslint-env jest */

// The module binds its listeners to document when it is imported.
import { copyMetadata, getDialog } from '../src/metadata-modal.js';

const JSONLD_URL = '/collections/x/metadata.jsonld';
const XML_URL = '/collections/x/metadata.xml';

function markup() {
  return `
    <button data-metadata-open="jsonld">view json</button>
    <button data-metadata-open="xml">view xml</button>
    <dialog data-metadata-modal data-wrap="true">
      <button class="btn-active" data-metadata-format="jsonld" aria-pressed="true" hx-get="${JSONLD_URL}">JSON-LD</button>
      <button data-metadata-format="xml" aria-pressed="false" hx-get="${XML_URL}">XML</button>
      <button class="btn-active" data-metadata-wrap aria-pressed="true">Wrap lines</button>
      <button data-metadata-copy data-copy-default-label="Copy" data-copy-success-label="Copied!">
        <span data-copy-label>Copy</span>
      </button>
      <a data-metadata-download href="${JSONLD_URL}" download>Download</a>
      <div data-metadata-container data-metadata-error-text="Could not load the metadata."></div>
    </dialog>
  `;
}

function swapIn(html) {
  const container = document.querySelector('[data-metadata-container]');
  container.innerHTML = html;
  container.dispatchEvent(
    new CustomEvent('htmx:afterSwap', { bubbles: true, detail: { target: container } }),
  );
  return container;
}

describe('metadata-modal', () => {
  beforeEach(() => {
    document.body.innerHTML = markup();
    // jsdom does not implement <dialog> methods.
    const dialog = getDialog();
    dialog.showModal = jest.fn(() => dialog.setAttribute('open', ''));
  });

  afterEach(() => {
    document.body.innerHTML = '';
    delete window.Prism;
  });

  test('opens the dialog on the requested format', () => {
    document.querySelector('[data-metadata-open="xml"]').click();

    const dialog = getDialog();
    expect(dialog.showModal).toHaveBeenCalledTimes(1);
    expect(dialog.querySelector('[data-metadata-format="xml"]').classList.contains('btn-active')).toBe(true);
    expect(dialog.querySelector('[data-metadata-format="jsonld"]').classList.contains('btn-active')).toBe(false);
  });

  test('download link and pressed state follow the format', () => {
    const dialog = getDialog();
    const download = dialog.querySelector('[data-metadata-download]');
    const xml = dialog.querySelector('[data-metadata-format="xml"]');
    const jsonld = dialog.querySelector('[data-metadata-format="jsonld"]');

    xml.click();
    expect(download.getAttribute('href')).toBe(XML_URL);
    expect(xml.getAttribute('aria-pressed')).toBe('true');
    expect(jsonld.getAttribute('aria-pressed')).toBe('false');

    jsonld.click();
    expect(download.getAttribute('href')).toBe(JSONLD_URL);
    expect(jsonld.getAttribute('aria-pressed')).toBe('true');
  });

  test('highlights the content after htmx swaps it in', () => {
    window.Prism = { highlightElement: jest.fn() };

    const container = swapIn('<pre><code class="language-xml">&lt;CMD/&gt;</code></pre>');

    expect(window.Prism.highlightElement).toHaveBeenCalledWith(container.querySelector('code'));
  });

  test('ignores swaps into other targets', () => {
    window.Prism = { highlightElement: jest.fn() };
    const other = document.createElement('div');
    other.innerHTML = '<pre><code>x</code></pre>';
    document.body.appendChild(other);

    other.dispatchEvent(
      new CustomEvent('htmx:afterSwap', { bubbles: true, detail: { target: other } }),
    );

    expect(window.Prism.highlightElement).not.toHaveBeenCalled();
  });

  test('shows a message when the request fails', () => {
    const container = swapIn('<pre><code>old</code></pre>');

    container.dispatchEvent(
      new CustomEvent('htmx:responseError', { bubbles: true, detail: { target: container } }),
    );

    expect(container.querySelector('code')).toBeNull();
    expect(container.querySelector('[role="alert"]').textContent).toBe('Could not load the metadata.');
  });

  test('wrap toggle switches the wrap state', () => {
    const dialog = getDialog();
    const toggle = dialog.querySelector('[data-metadata-wrap]');

    toggle.click();
    expect(dialog.dataset.wrap).toBe('false');
    expect(toggle.getAttribute('aria-pressed')).toBe('false');

    toggle.click();
    expect(dialog.dataset.wrap).toBe('true');
  });

  test('copies the shown metadata and confirms it', async () => {
    const writeText = jest.fn(() => Promise.resolve());
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    swapIn('<pre><code>{"a": 1}</code></pre>');

    const dialog = getDialog();
    const button = dialog.querySelector('[data-metadata-copy]');
    const copied = await copyMetadata(dialog, button);

    expect(copied).toBe(true);
    expect(writeText).toHaveBeenCalledWith('{"a": 1}');
    expect(button.querySelector('[data-copy-label]').textContent).toBe('Copied!');
  });
});
