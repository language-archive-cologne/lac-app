/**
 * BLAM metadata viewer (JSON-LD / XML) on the collection and bundle pages.
 *
 * The page CSP blocks inline scripts and hx-on handlers, so all behaviour
 * is bound here through data attributes:
 *
 *   [data-metadata-open="jsonld|xml"]  button that opens the dialog
 *   [data-metadata-modal]              the <dialog>
 *   [data-metadata-format]             format button, loads content with hx-get
 *   [data-metadata-container]          htmx target for the preview partial
 *   [data-metadata-download]           link that follows the active format
 *   [data-metadata-copy]               copies the shown metadata
 *   [data-metadata-wrap]               toggles line wrapping
 */

const COPY_RESET_MS = 1500;

function closest(target, selector) {
  return target && typeof target.closest === 'function' ? target.closest(selector) : null;
}

export function getDialog(root = document) {
  return root.querySelector('[data-metadata-modal]');
}

function getFormatButton(dialog, format) {
  return dialog.querySelector('[data-metadata-format="' + format + '"]');
}

export function setActiveFormat(dialog, format) {
  dialog.querySelectorAll('[data-metadata-format]').forEach((button) => {
    const active = button.dataset.metadataFormat === format;
    button.classList.toggle('btn-active', active);
    button.setAttribute('aria-pressed', String(active));
  });

  const active = getFormatButton(dialog, format);
  const download = dialog.querySelector('[data-metadata-download]');
  if (active && download) {
    download.setAttribute('href', active.getAttribute('hx-get'));
  }
}

export function openMetadataModal(dialog, format) {
  const button = getFormatButton(dialog, format);
  if (!button) return;

  if (!dialog.open) {
    if (typeof dialog.showModal === 'function') {
      dialog.showModal();
    } else {
      dialog.setAttribute('open', '');
    }
  }
  // The click sets the active format and lets htmx load the content.
  button.click();
}

export function setWrap(dialog, wrap) {
  dialog.dataset.wrap = String(wrap);
  const toggle = dialog.querySelector('[data-metadata-wrap]');
  if (toggle) {
    toggle.classList.toggle('btn-active', wrap);
    toggle.setAttribute('aria-pressed', String(wrap));
  }
}

export function highlight(container) {
  const code = container.querySelector('code');
  if (code && window.Prism) {
    window.Prism.highlightElement(code);
  }
}

function showError(container) {
  const message = document.createElement('p');
  message.className = 'p-5 text-sm text-error';
  message.setAttribute('role', 'alert');
  message.textContent = container.dataset.metadataErrorText || 'Could not load the metadata.';
  container.replaceChildren(message);
}

export function copyMetadata(dialog, button) {
  const code = dialog.querySelector('[data-metadata-container] code');
  if (!code || !code.textContent || !navigator.clipboard) {
    return Promise.resolve(false);
  }

  return navigator.clipboard.writeText(code.textContent).then(() => {
    const label = button.querySelector('[data-copy-label]');
    if (label && button.dataset.copySuccessLabel) {
      label.textContent = button.dataset.copySuccessLabel;
      window.setTimeout(() => {
        label.textContent = button.dataset.copyDefaultLabel || '';
      }, COPY_RESET_MS);
    }
    return true;
  });
}

function isContainer(target) {
  return Boolean(target && target.matches && target.matches('[data-metadata-container]'));
}

export function bindMetadataModal(root = document) {
  const onClick = (event) => {
    const dialog = getDialog(root);
    if (!dialog) return;

    const opener = closest(event.target, '[data-metadata-open]');
    if (opener) {
      openMetadataModal(dialog, opener.dataset.metadataOpen);
      return;
    }

    const formatButton = closest(event.target, '[data-metadata-format]');
    if (formatButton) {
      setActiveFormat(dialog, formatButton.dataset.metadataFormat);
      return;
    }

    const wrapToggle = closest(event.target, '[data-metadata-wrap]');
    if (wrapToggle) {
      setWrap(dialog, dialog.dataset.wrap !== 'true');
      return;
    }

    const copyButton = closest(event.target, '[data-metadata-copy]');
    if (copyButton) {
      copyMetadata(dialog, copyButton).catch((error) => {
        console.error('[lac-metadata]', error);
      });
    }
  };

  const onBeforeRequest = (event) => {
    const target = event.detail && event.detail.target;
    if (isContainer(target)) target.setAttribute('aria-busy', 'true');
  };

  const onAfterSwap = (event) => {
    const target = event.detail && event.detail.target;
    if (!isContainer(target)) return;
    target.removeAttribute('aria-busy');
    highlight(target);
  };

  const onError = (event) => {
    const target = event.detail && event.detail.target;
    if (!isContainer(target)) return;
    target.removeAttribute('aria-busy');
    showError(target);
  };

  root.addEventListener('click', onClick);
  root.addEventListener('htmx:beforeRequest', onBeforeRequest);
  root.addEventListener('htmx:afterSwap', onAfterSwap);
  root.addEventListener('htmx:responseError', onError);
  root.addEventListener('htmx:sendError', onError);

  return () => {
    root.removeEventListener('click', onClick);
    root.removeEventListener('htmx:beforeRequest', onBeforeRequest);
    root.removeEventListener('htmx:afterSwap', onAfterSwap);
    root.removeEventListener('htmx:responseError', onError);
    root.removeEventListener('htmx:sendError', onError);
  };
}

if (typeof document !== 'undefined') {
  bindMetadataModal(document);
}
