"""What each marketplace offers for automatic data access, as checked on CHECKED.

DataKart has no live connection to any marketplace. This file records what was found about
getting one, so the Marketplaces page can say it plainly. Re-check before building a connection:
programmes and terms change.

gate:
    self_serve      a seller can set up API access for their own account
    partner_gated   access is enabled by the platform, usually for integration partners
    portal_or_email purchase orders come through a vendor portal or email; API access is limited
"""

CHECKED = "2026-12-28"

ACCESS = {
    "amazon": {
        "gate": "self_serve",
        "summary": ("Amazon's Selling Partner API (SP-API). A seller with a Professional account can register as "
                    "a private developer for their own account in Seller Central. Amazon reviews the developer "
                    "profile, the data asked for and how it will be protected."),
        "needs": ["Professional seller account", "Developer profile approved by Amazon",
                  "Following Amazon's Acceptable Use and Data Protection policies"],
        "official": True,
        "sources": [
            ("SP-API registration overview", "https://developer-docs.amazon.com/sp-api/docs/sp-api-registration-overview"),
            ("Register as a private SP-API developer",
             "https://developer-docs.amazon.com/sp-api/docs/register-as-a-private-developer"),
        ],
    },
    "flipkart": {
        "gate": "self_serve",
        "summary": ("Flipkart Marketplace Seller APIs (orders, listings, inventory, returns). A registered seller "
                    "can create a self-access application under Seller Dashboard, Manage Profile, Developer Access. "
                    "Flipkart says those credentials must not be shared with a third party; other tools need "
                    "Flipkart's third-party application route."),
        "needs": ["Registered Flipkart seller", "Self-access application in Developer Access",
                  "Flipkart Developers Program and API Licence Agreement"],
        "official": True,
        "sources": [
            ("Flipkart Marketplace Seller APIs", "https://seller.flipkart.com/api-docs/FMSAPI.html"),
            ("API platform documentation", "https://flipkart.github.io/fk-api-platform-docs/docs/intro"),
        ],
    },
    "meesho": {
        "gate": "partner_gated",
        "summary": ("No public developer portal was found. Integration partners describe a supplier API that "
                    "Meesho enables on request through its integrations team, mostly for order-management "
                    "software partners."),
        "needs": ["Active Meesho supplier account", "Approval from Meesho's integration team"],
        "official": False,
        "sources": [
            ("Fynd Konnect: connecting Meesho",
             "https://documentation.fynd.com/konnect/channels/marketplaces-webstores/meesho/register-on-meesho"),
        ],
    },
    "myntra": {
        "gate": "partner_gated",
        "summary": ("No public self-serve developer portal was found. Order-management partners connect "
                    "through credentials and tokens that Myntra issues for the seller's Partner Portal account."),
        "needs": ["Active Myntra partner account", "Credentials or tokens issued by Myntra"],
        "official": False,
        "sources": [
            ("Base.com: Myntra (PPMP) integration guide",
             "https://base.com/en-EN/help/knowledgebase/myntra-ppmp-integration-guide-for-base/"),
        ],
    },
    "blinkit": {
        "gate": "partner_gated",
        "summary": ("Blinkit sends purchase orders to approved vendors. Integration partners describe an "
                    "invite-only setup that Blinkit enables per vendor ID; some tools instead read the purchase "
                    "order emails."),
        "needs": ["Approved Blinkit vendor", "Enablement by Blinkit for each vendor ID"],
        "official": False,
        "sources": [
            ("Base.com: Blinkit integration guide",
             "https://base.com/en-EN/help/knowledgebase/blinkit-integration-setup-for-base-detailed-user-guide/"),
        ],
    },
    "zepto": {
        "gate": "portal_or_email",
        "summary": ("Zepto's Brand Portal shows purchase orders, stock and invoices. Integration partners mostly "
                    "read purchase orders from email; one describes a newer EDI API for existing vendors that "
                    "Zepto support enables."),
        "needs": ["Approved Zepto brand partner", "Zepto support to enable any API (EDI) access"],
        "official": False,
        "sources": [
            ("Unicommerce: Zepto EDI integration", "https://support.unicommerce.com/?p=15916"),
        ],
    },
}
