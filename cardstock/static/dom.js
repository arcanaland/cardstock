// Helpers the page scripts share.

/** Whether the visitor allows motion. */
export function allowsMotion() {
  return !matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * The first element matching a selector. Throws if the template no longer has it.
 * @template {HTMLElement} T
 * @param {string} selector
 * @param {new () => T} type
 * @returns {T}
 */
export function need(selector, type) {
  const element = document.querySelector(selector);
  if (!(element instanceof type)) throw new Error(`no ${type.name} matches ${selector}`);
  return element;
}

/**
 * Every HTML element matching a selector, in page order.
 * @param {string} selector
 * @param {ParentNode} [root]
 */
export function all(selector, root = document) {
  return [...root.querySelectorAll(selector)].filter((el) => el instanceof HTMLElement);
}

/**
 * The element matching a selector that an event happened in, if any.
 * @param {Event} event
 * @param {string} selector
 */
export function closest(event, selector) {
  if (!(event.target instanceof Element)) return null;
  const element = event.target.closest(selector);
  return element instanceof HTMLElement ? element : null;
}

/**
 * Close a dialog on a press and release both outside it, in Safari, which has no closedby="any".
 * @param {HTMLDialogElement} dialog
 * @param {() => void} close
 */
export function onPressOutside(dialog, close) {
  if ("closedBy" in HTMLDialogElement.prototype) return;
  /** @param {PointerEvent} event */
  const isOutside = (event) => {
    const box = dialog.getBoundingClientRect();
    return event.clientX < box.left || event.clientX > box.right ||
      event.clientY < box.top || event.clientY > box.bottom;
  };
  let pressedOutside = false;
  dialog.addEventListener("pointerdown", (event) => {
    pressedOutside = isOutside(event);
  });
  dialog.addEventListener("pointerup", (event) => {
    if (pressedOutside && isOutside(event)) close();
  });
}
