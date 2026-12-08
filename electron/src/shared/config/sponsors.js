// Single source of truth for kenstudiovoicerust sponsors + contact links.
// Maintained by Ken (ruanhou23) — https://github.com/ruanhou23/-kenstudiovoicerust

import { GITHUB_SPONSORS_URL, KOFI_URL } from '../utils/donateLinks';

const REPO = 'https://github.com/ruanhou23/-kenstudiovoicerust';

/**
 * Active sponsors. Empty by default in clean personal builds — the Support page
 * renders an unobtrusive empty placeholder and the Home page hides the banner.
 *
 * @type {{ name: string, logoUrl: string, url: string, tier: string }[]}
 */
export const SPONSORS = [];

export const SPONSOR_TIERS = ['strategic', 'partner', 'supporter', 'backer'];

export const SPONSOR_CONTACT = {
  githubIssue: `${REPO}/issues/new?template=sponsor.yml`,
  githubSponsors: GITHUB_SPONSORS_URL,
  kofi: KOFI_URL,
  docsUrl: `${REPO}/blob/main/SPONSORS.md`,
};
