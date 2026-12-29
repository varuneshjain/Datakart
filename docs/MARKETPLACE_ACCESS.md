# Marketplace API access

Checked on 28/12/2026. DataKart has **no live connection** to any marketplace. Data comes from CSV or Excel
imports, or from synthetic demo data. This page records what each marketplace offers, so a future connection
starts from facts. Programmes and terms change: check again before building one.

| Marketplace | Access | What it takes | Source |
|---|---|---|---|
| Amazon | **Self-serve.** Selling Partner API (SP-API). A Professional seller can register as a private developer for their own account in Seller Central; Amazon reviews the profile, the data requested and how it is protected. | Professional account; approved developer profile; Amazon's Acceptable Use and Data Protection policies | Official: [SP-API registration](https://developer-docs.amazon.com/sp-api/docs/sp-api-registration-overview), [private developer](https://developer-docs.amazon.com/sp-api/docs/register-as-a-private-developer) |
| Flipkart | **Self-serve.** Marketplace Seller APIs (orders, listings, inventory, returns). A registered seller creates a self-access application in Seller Dashboard, Manage Profile, Developer Access. Those credentials must not be shared with third parties. | Registered seller; self-access application; Flipkart's API licence agreement | Official: [Seller APIs](https://seller.flipkart.com/api-docs/FMSAPI.html), [API platform docs](https://flipkart.github.io/fk-api-platform-docs/docs/intro) |
| Meesho | **Needs approval.** No public developer portal found. Partners describe a supplier API enabled on request by Meesho's integration team. | Active supplier account; Meesho's approval | Partner docs: [Fynd Konnect](https://documentation.fynd.com/konnect/channels/marketplaces-webstores/meesho/register-on-meesho) |
| Myntra | **Needs approval.** No public self-serve developer portal found. Partners use credentials or tokens issued by Myntra for the Partner Portal account. | Active partner account; credentials from Myntra | Partner docs: [Base.com Myntra (PPMP)](https://base.com/en-EN/help/knowledgebase/myntra-ppmp-integration-guide-for-base/) |
| Blinkit | **Needs approval.** Purchase orders to approved vendors; partners describe invite-only enablement per vendor ID, or reading purchase order emails. | Approved vendor; enablement by Blinkit | Partner docs: [Base.com Blinkit](https://base.com/en-EN/help/knowledgebase/blinkit-integration-setup-for-base-detailed-user-guide/) |
| Zepto | **Mostly portal and email.** The Brand Portal shows purchase orders, stock and invoices; partners mostly parse purchase order emails, and one describes an EDI API that Zepto support enables for existing vendors. | Approved brand partner; Zepto support for any API access | Partner docs: [Unicommerce Zepto EDI](https://support.unicommerce.com/?p=15916) |

## What this means for DataKart

- A seller could connect **their own** Amazon or Flipkart account through the official APIs. DataKart offering this
  to many sellers is different: Amazon then treats it as a public application (Selling Partner Appstore listing and a
  full security review), and Flipkart requires its third-party application route.
- For Meesho, Myntra, Blinkit and Zepto, a connection depends on the platform's approval. Until then, CSV and Excel
  imports are the honest route.
- The Marketplaces page (Import data, Marketplaces) shows this, with the data DataKart holds for each marketplace.
  The notes live in `backend/app/marketplaces/access.py`.
