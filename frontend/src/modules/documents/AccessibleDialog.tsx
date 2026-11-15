import { useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";

const FOCUSABLE_SELECTOR = [
  "a[href]",
  "button:not([disabled])",
  "input:not([disabled])",
  "select:not([disabled])",
  "textarea:not([disabled])",
  "[tabindex]:not([tabindex='-1'])",
].join(",");

interface BackgroundState {
  count: number;
  inert: string | null;
  ariaHidden: string | null;
}

const backgroundStates = new Map<HTMLElement, BackgroundState>();
const dialogStack: symbol[] = [];

function acquireBackground(element: HTMLElement) {
  const previous = backgroundStates.get(element);
  if (previous) {
    previous.count += 1;
    return;
  }
  backgroundStates.set(element, {
    count: 1,
    inert: element.getAttribute("inert"),
    ariaHidden: element.getAttribute("aria-hidden"),
  });
  element.setAttribute("inert", "");
  element.setAttribute("aria-hidden", "true");
}

function releaseBackground(element: HTMLElement) {
  const state = backgroundStates.get(element);
  if (!state) return;
  state.count -= 1;
  if (state.count > 0) return;
  if (state.inert === null) element.removeAttribute("inert");
  else element.setAttribute("inert", state.inert);
  if (state.ariaHidden === null) element.removeAttribute("aria-hidden");
  else element.setAttribute("aria-hidden", state.ariaHidden);
  backgroundStates.delete(element);
}

function focusableElements(dialog: HTMLElement): HTMLElement[] {
  return Array.from(dialog.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter((element) => (
    element.tabIndex >= 0 && !element.hasAttribute("disabled")
  ));
}

export function AccessibleDialog({
  labelledBy,
  onClose,
  children,
  className = "documents-dialog",
  backdropClassName = "documents-dialog-backdrop",
}: {
  labelledBy: string;
  onClose: () => void;
  children: ReactNode;
  className?: string;
  backdropClassName?: string;
}) {
  const dialogRef = useRef<HTMLElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const tokenRef = useRef(Symbol("documents-dialog"));
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  const [portalNode] = useState(() => {
    const node = document.createElement("div");
    node.dataset.documentsDialogRoot = "";
    return node;
  });

  useEffect(() => {
    const token = tokenRef.current;
    previousFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    document.body.appendChild(portalNode);
    const backgrounds = Array.from(new Set([
      ...Array.from(document.body.children).filter((child): child is HTMLElement => (
        child instanceof HTMLElement && child !== portalNode
      )),
      ...Array.from(document.querySelectorAll<HTMLElement>(".documents-page")),
    ]));
    for (const background of backgrounds) acquireBackground(background);
    dialogStack.push(token);

    const dialog = dialogRef.current;
    focusableElements(dialog ?? portalNode)[0]?.focus();

    const handleDocumentKeyDown = (event: KeyboardEvent) => {
      if (dialogStack.at(-1) !== token || event.key !== "Escape") return;
      event.preventDefault();
      onCloseRef.current();
    };
    document.addEventListener("keydown", handleDocumentKeyDown);
    return () => {
      document.removeEventListener("keydown", handleDocumentKeyDown);
      const stackIndex = dialogStack.lastIndexOf(token);
      if (stackIndex >= 0) dialogStack.splice(stackIndex, 1);
      for (const background of backgrounds) releaseBackground(background);
      portalNode.remove();
      previousFocusRef.current?.focus();
    };
  }, [portalNode]);

  const handleKeyDown = (event: ReactKeyboardEvent<HTMLElement>) => {
    if (event.key !== "Tab") return;
    const dialog = dialogRef.current;
    if (!dialog) return;
    const focusable = focusableElements(dialog);
    if (!focusable.length) {
      event.preventDefault();
      dialog.focus();
      return;
    }
    const first = focusable[0];
    const last = focusable.at(-1)!;
    if (event.shiftKey && (document.activeElement === first || !dialog.contains(document.activeElement))) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };

  return createPortal(
    <div className={backdropClassName} role="presentation">
      <section
        ref={dialogRef}
        className={className}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        tabIndex={-1}
        onKeyDown={handleKeyDown}
      >
        {children}
      </section>
    </div>,
    portalNode,
  );
}
