import { useEffect, useRef, type RefObject } from 'react';

const FOCUSABLE_SELECTOR = [
    'a[href]',
    'button:not([disabled])',
    'textarea:not([disabled])',
    'input:not([disabled]):not([type="hidden"])',
    'select:not([disabled])',
    '[tabindex]:not([tabindex="-1"])',
].join(', ');

function getFocusableElements(container: HTMLElement): HTMLElement[] {
    return Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
        (el) => !el.hasAttribute('disabled') && !el.closest('[aria-hidden="true"]'),
    );
}

interface UseAccessibleDialogOptions {
    isOpen: boolean;
    onClose: () => void;
    initialFocusRef?: RefObject<HTMLElement | null>;
}

export function useAccessibleDialog({
    isOpen,
    onClose,
    initialFocusRef,
}: UseAccessibleDialogOptions): RefObject<HTMLDivElement | null> {
    const dialogRef = useRef<HTMLDivElement | null>(null);
    const onCloseRef = useRef(onClose);

    useEffect(() => {
        onCloseRef.current = onClose;
    }, [onClose]);

    useEffect(() => {
        if (!isOpen) return undefined;

        const previousFocused =
            document.activeElement instanceof HTMLElement ? document.activeElement : null;
        const previousOverflow = document.body.style.overflow;
        document.body.style.overflow = 'hidden';

        const frameId = window.requestAnimationFrame(() => {
            const container = dialogRef.current;
            if (!container) return;
            const preferred = initialFocusRef?.current;
            if (preferred && container.contains(preferred)) {
                preferred.focus();
                return;
            }
            const focusables = getFocusableElements(container);
            if (focusables.length > 0) {
                focusables[0].focus();
            } else {
                container.focus();
            }
        });

        const handleKeyDown = (event: KeyboardEvent) => {
            if (event.key === 'Escape') {
                event.preventDefault();
                event.stopPropagation();
                onCloseRef.current();
                return;
            }

            if (event.key !== 'Tab') return;
            const container = dialogRef.current;
            if (!container) return;

            const focusables = getFocusableElements(container);
            if (focusables.length === 0) {
                event.preventDefault();
                container.focus();
                return;
            }

            const first = focusables[0];
            const last = focusables[focusables.length - 1];
            const active = document.activeElement;

            if (event.shiftKey) {
                if (active === first || active === container || !container.contains(active)) {
                    event.preventDefault();
                    last.focus();
                }
            } else if (active === last || !container.contains(active)) {
                event.preventDefault();
                first.focus();
            }
        };

        document.addEventListener('keydown', handleKeyDown, true);

        return () => {
            window.cancelAnimationFrame(frameId);
            document.removeEventListener('keydown', handleKeyDown, true);
            document.body.style.overflow = previousOverflow;
            if (previousFocused && previousFocused.isConnected) {
                previousFocused.focus();
            }
        };
    }, [isOpen, initialFocusRef]);

    return dialogRef;
}
