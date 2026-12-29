import type { SidebarConfig, SidebarRoot } from 'src/utils/types';

/**
 * The bottom tab places in order, before Search. Each takes the first of its
 * groups that the sidebar offers, so POS stands in for Purchases (spec 0049).
 */
const TAB_PLACES = [
  ['dashboard'],
  ['sales'],
  ['pos', 'purchases'],
  ['reports'],
];

/** The sidebar groups that get a bottom tab; a place with no group is left out. */
export function getTabGroups(groups: SidebarConfig): SidebarRoot[] {
  return TAB_PLACES.flatMap(
    (names) =>
      names
        .map((name) => groups.find((group) => group.name === name))
        .find(Boolean) ?? []
  );
}
