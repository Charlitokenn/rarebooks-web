/**
 * Whether /books shows the Online Store screen and publishing. Off until buyers
 * can check out, so a real shop never shares half a store. Spec 0044 removes
 * the `books_store_preview` flag behind it (spec 0041).
 */
export function storePreviewOn(): boolean {
  return !!globalThis.window?.frappe?.boot?.books?.store_preview;
}
