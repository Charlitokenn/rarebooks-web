/**
 * Whether the shop ever turned its online store on, as the boot says. Online
 * Orders shows from then on, also while the store is off (spec 0045 AC-20).
 */
export function storeOpened(): boolean {
  return !!globalThis.window?.frappe?.boot?.books?.store_opened;
}
