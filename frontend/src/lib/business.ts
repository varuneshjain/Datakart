import type { Organization } from "@/lib/api";

/** The business chosen in the header, remembered in this browser. Every page reads the same choice. */
const CHOSEN_BUSINESS = "datakart.business";
// The key used before the rename, read so the chosen business is not forgotten.
const OLD_CHOSEN_BUSINESS = "marketmind.business";

export function readChosenBusiness(): string | null {
  try {
    return (
      window.localStorage.getItem(CHOSEN_BUSINESS) ??
      window.localStorage.getItem(OLD_CHOSEN_BUSINESS)
    );
  } catch {
    return null;
  }
}

export function saveChosenBusiness(id: string): void {
  try {
    window.localStorage.setItem(CHOSEN_BUSINESS, id);
  } catch {
    // Not remembering the choice is fine.
  }
}

/** The chosen business if the user still belongs to it, otherwise their first. */
export function pickBusiness(
  organizations: Organization[],
  chosenId: string | null,
): Organization | undefined {
  return organizations.find((item) => item.id === chosenId) ?? organizations[0];
}
