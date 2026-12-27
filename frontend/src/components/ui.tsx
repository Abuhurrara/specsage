"use client";

import { CircleAlert, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef, useState, type ComponentProps, type ReactNode } from "react";
import { useI18n } from "@/i18n/context";
import { useErrorText } from "@/lib/errors";

const variants = {
  primary: "bg-ink text-white hover:bg-ink/85",
  secondary: "border border-edge bg-white hover:bg-plane",
  danger: "bg-bad text-white hover:bg-bad/90",
  quiet: "hover:bg-plane",
};
const buttonClass =
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-md px-4 py-2 font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50";

type Variant = keyof typeof variants;

export function Button({
  variant = "primary",
  className = "",
  type = "button",
  ...props
}: ComponentProps<"button"> & { variant?: Variant }) {
  return (
    <button type={type} className={`${buttonClass} ${variants[variant]} ${className}`} {...props} />
  );
}

export function ButtonLink({
  variant = "primary",
  className = "",
  ...props
}: ComponentProps<typeof Link> & { variant?: Variant }) {
  return <Link className={`${buttonClass} ${variants[variant]} ${className}`} {...props} />;
}

/** A button with only an icon. The label is read aloud and shown as a tooltip. */
export function IconButton({
  label,
  className = "",
  ...props
}: ComponentProps<"button"> & { label: string }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={`text-soft hover:bg-plane hover:text-ink grid size-10 shrink-0 place-items-center rounded-md transition-colors disabled:opacity-50 ${className}`}
      {...props}
    />
  );
}

export const inputClass =
  "min-h-10 w-full rounded-md border border-edge bg-white px-3 py-2 placeholder:text-soft";

export function Field({
  label,
  hint,
  ...props
}: ComponentProps<"input"> & { label: string; hint?: string }) {
  const id = useId();
  return (
    <div className="grid grid-cols-1 gap-1.5">
      <label htmlFor={id} className="font-medium">
        {label}
      </label>
      <input
        id={id}
        aria-describedby={hint ? `${id}-hint` : undefined}
        className={inputClass}
        {...props}
      />
      {hint ? (
        <p id={`${id}-hint`} className="text-soft text-sm">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

export function ErrorNote({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useI18n();
  const text = useErrorText();
  if (!error) return null;
  return (
    <div
      role="alert"
      className="bg-bad-wash text-bad flex flex-wrap items-center gap-x-3 gap-y-2 rounded-md px-4 py-3"
    >
      <CircleAlert aria-hidden className="size-5 shrink-0" />
      <p className="min-w-0 flex-1">{text(error)}</p>
      {onRetry ? (
        <button type="button" onClick={onRetry} className="font-medium underline">
          {t.retry}
        </button>
      ) : null}
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden className={`bg-line/70 animate-blink rounded-md ${className}`} />;
}

export function Loading({ children }: { children: ReactNode }) {
  const { t } = useI18n();
  return (
    <div role="status">
      <span className="sr-only">{t.loading}</span>
      {children}
    </div>
  );
}

/** The browser's own modal dialog, which keeps the focus inside and closes with Escape. */
export function Dialog({
  title,
  onClose,
  children,
  className = "m-auto w-full max-w-md rounded-lg p-6",
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  className?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const { t } = useI18n();
  const id = useId();
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        if (event.target === ref.current) onClose();
      }}
      className={`text-ink bg-white ${className}`}
    >
      <div className="mb-3 flex items-start justify-between gap-4">
        <h2 id={id} className="pt-1.5 text-lg font-semibold break-words">
          {title}
        </h2>
        <IconButton label={t.close} onClick={onClose} className="-me-2">
          <X aria-hidden className="size-5" />
        </IconButton>
      </div>
      {children}
    </dialog>
  );
}

export function ConfirmDialog({
  title,
  text,
  action,
  onConfirm,
  onClose,
}: {
  title: string;
  text: string;
  action: string;
  onConfirm: () => Promise<unknown>;
  onClose: () => void;
}) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      await onConfirm();
      onClose();
    } catch (reason) {
      setError(reason);
      setBusy(false);
    }
  }

  return (
    <Dialog title={title} onClose={onClose}>
      <div className="grid grid-cols-1 gap-5">
        <p className="text-soft break-words">{text}</p>
        <ErrorNote error={error} />
        <div className="flex flex-wrap justify-end gap-3">
          <Button variant="secondary" onClick={onClose}>
            {t.cancel}
          </Button>
          <Button variant="danger" onClick={confirm} disabled={busy}>
            {action}
          </Button>
        </div>
      </div>
    </Dialog>
  );
}

export function CopyButton({ text, label }: { text: string; label?: string }) {
  const { t } = useI18n();
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      onClick={async () => {
        await navigator.clipboard.writeText(text);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      }}
      className="hover:bg-plane text-soft hover:text-ink min-h-10 rounded-md px-3 text-sm font-medium"
    >
      <span aria-live="polite">{copied ? t.copied : (label ?? t.copy)}</span>
    </button>
  );
}

export function Logo() {
  return (
    <span dir="ltr" className="text-lg font-semibold tracking-tight">
      <span className="highlight">Spec</span>Sage
    </span>
  );
}
