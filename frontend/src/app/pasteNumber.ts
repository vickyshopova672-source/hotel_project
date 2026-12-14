import type { ClipboardEvent } from "react";

/** "1 234,50", "1.234,50" and "1,234.50" -> "1234.50". The last separator is the decimal one. */
export function normalizeNumber(text: string): string {
  const compact = text.replace(/\s/g, "");
  const last = Math.max(compact.lastIndexOf(","), compact.lastIndexOf("."));
  if (last < 0) return compact;
  return `${compact.slice(0, last).replace(/[.,]/g, "")}.${compact.slice(last + 1)}`;
}

/** The number field understands a comma only when it is typed; a pasted "129,90" would become 12990. */
export function pasteNumber(event: ClipboardEvent<HTMLInputElement>) {
  const text = event.clipboardData.getData("text");
  if (!text.includes(",")) return;
  event.preventDefault();
  const input = event.currentTarget;
  const start = input.selectionStart ?? input.value.length;
  const end = input.selectionEnd ?? start;
  const pasted = normalizeNumber(text);
  // Through the native setter and an event, so that React sees it as typed by the user.
  const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set;
  setValue?.call(input, input.value.slice(0, start) + pasted + input.value.slice(end));
  input.setSelectionRange(start + pasted.length, start + pasted.length);
  input.dispatchEvent(new Event("input", { bubbles: true }));
}
