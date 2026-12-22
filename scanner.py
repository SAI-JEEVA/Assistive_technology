
import base64
from urllib.parse import urlparse

from playwright.sync_api import (
    sync_playwright,
    TimeoutError as PlaywrightTimeoutError
)


def validate_url(url):
    """Validate the website URL."""
    parsed = urlparse(url.strip())

    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Enter a valid HTTP or HTTPS URL.")

    return url.strip()


def scan_website(url):
    url = validate_url(url)

    results = []
    failed_image_urls = set()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_default_timeout(10000)

        # Capture image network failures and HTTP errors.
        def track_image_response(response):
            try:
                if response.request.resource_type == "image":
                    if response.status >= 400:
                        failed_image_urls.add(response.url)
            except Exception:
                pass

        def track_image_failure(request):
            try:
                if request.resource_type == "image":
                    failed_image_urls.add(request.url)
            except Exception:
                pass

        page.on("response", track_image_response)
        page.on("requestfailed", track_image_failure)

        try:
            page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=30000
            )

            # Scroll to encourage lazy-loaded images to load.
            page.evaluate("""
                async () => {
                    const step = Math.max(300, window.innerHeight);
                    const maxScroll = document.body.scrollHeight;

                    for (let y = 0; y < maxScroll; y += step) {
                        window.scrollTo(0, y);

                        await new Promise(resolve =>
                            setTimeout(resolve, 250)
                        );
                    }

                    window.scrollTo(0, 0);
                }
            """)

            page.wait_for_timeout(2000)

            # ------------------------------------------------
            # AXE-CORE ACCESSIBILITY SCAN
            # ------------------------------------------------

            try:
                page.add_script_tag(
                    url="https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.3/axe.min.js"
                )

                axe_results = page.evaluate("""
                    async () => {
                        const report = await axe.run(document);

                        return report.violations.map(violation => ({
                            id: violation.id,
                            impact: violation.impact || "unknown",
                            description: violation.help,
                            help_url: violation.helpUrl,
                            tags: violation.tags,

                            nodes: violation.nodes.map(node => ({
                                target: node.target.join(", "),
                                summary: node.failureSummary || "",
                                html: node.html || ""
                            }))
                        }));
                    }
                """)

                for violation in axe_results:
                    for node in violation["nodes"]:

                        wcag_tags = [
                            tag for tag in violation["tags"]
                            if tag.startswith("wcag")
                        ]

                        results.append({
                            "type": "WCAG",
                            "issue": violation["description"],
                            "element": node["target"],
                            "details": node["summary"],
                            "severity": violation["impact"].title(),
                            "suggestion": (
                                f"Rule: {violation['id']}. "
                                f"Review: {violation['help_url']}"
                            ),
                            "html": node["html"],
                            "wcag_tags": ", ".join(wcag_tags),
                            "rule_id": violation["id"],
                            "help_url": violation["help_url"]
                        })

            except Exception as error:
                results.append({
                    "type": "Website",
                    "issue": "axe-core scan unavailable",
                    "element": url,
                    "details": str(error),
                    "severity": "Info",
                    "suggestion": "Check internet access and try again."
                })

            # ------------------------------------------------
            # IMAGE AND BUTTON CHECKS
            # ------------------------------------------------

            elements = page.evaluate("""
                () => {
                    const issues = [];

                    const addIssue = (
                        type, issue, element, details, severity, suggestion
                    ) => {
                        issues.push({
                            type,
                            issue,
                            element,
                            details,
                            severity,
                            suggestion
                        });
                    };

                    // IMAGE CHECKS
                    document.querySelectorAll("img").forEach((img, index) => {
                        const src = img.getAttribute("src") || "";
                        const currentSrc = img.currentSrc || "";

                        const dataSrc =
                            img.getAttribute("data-src") ||
                            img.getAttribute("data-lazy-src") ||
                            img.getAttribute("data-original") ||
                            "";

                        const srcset =
                            img.getAttribute("srcset") ||
                            img.getAttribute("data-srcset") ||
                            "";

                        const alt = img.getAttribute("alt");

                        const imageUrl =
                            currentSrc || src || dataSrc || srcset;

                        const hasDeferredSource = Boolean(dataSrc || srcset);

                        // Extra image information for the gallery.
                        const imageInfo = {
                            image_index: index,
                            image_url: imageUrl,
                            alt_text: alt,
                            image_status:
                                img.complete && img.naturalWidth > 0
                                    ? "Loaded"
                                    : "Not loaded",
                            image_width: img.naturalWidth,
                            image_height: img.naturalHeight,
                            html: img.outerHTML
                        };

                        const addImageIssue = (
                            issue, details, severity, suggestion
                        ) => {
                            issues.push({
                                type: "Image",
                                issue,
                                element: imageUrl || `Image ${index + 1}`,
                                details,
                                severity,
                                suggestion,
                                ...imageInfo
                            });
                        };

                        if (!imageUrl) {
                            addImageIssue(
                                "Missing image source",
                                "No src, srcset or recognised lazy-load source found.",
                                "Warning",
                                "Check whether the image source is missing or supplied by JavaScript."
                            );

                            return;
                        }

                        // Missing alt attribute.
                        if (alt === null) {
                            addImageIssue(
                                "Missing alt attribute",
                                "The image does not have an alt attribute.",
                                "Warning",
                                "Add meaningful alternative text, or alt='' if the image is decorative."
                            );
                        }

                        // Empty alt attribute.
                        else if (alt.trim() === "") {
                            addImageIssue(
                                "Empty alt text - review",
                                "An empty alt may be correct for a decorative image.",
                                "Info",
                                "Check whether the image is decorative or conveys important information."
                            );
                        }

                        // Image loading check.
                        if (img.complete && img.naturalWidth === 0) {
                            if (hasDeferredSource && !currentSrc) {
                                addImageIssue(
                                    "Possible lazy-loaded image",
                                    "A deferred image source exists, but the image is not currently loaded.",
                                    "Info",
                                    "Check whether the page's lazy-loading script loads this image."
                                );
                            } else {
                                addImageIssue(
                                    "Image failed to load",
                                    "The browser reports that the image has zero natural width.",
                                    "Error",
                                    "Check the image URL, server response and browser console."
                                );
                            }
                        }
                    });

                    // BUTTON CHECKS
                    const buttons = document.querySelectorAll(
                        'button, input[type="button"], input[type="submit"], [role="button"]'
                    );

                    buttons.forEach((button, index) => {
                        const ariaLabel =
                            button.getAttribute("aria-label") || "";

                        const labelledBy =
                            button.getAttribute("aria-labelledby");

                        const labelledByText = labelledBy
                            ? labelledBy.split(/\\s+/)
                                .map(id =>
                                    document.getElementById(id)?.innerText || ""
                                )
                                .join(" ")
                            : "";

                        const visibleText =
                            button.innerText || button.value || "";

                        const imageAlt = Array.from(
                            button.querySelectorAll("img[alt]")
                        ).map(img => img.alt).join(" ");

                        const title =
                            button.getAttribute("title") || "";

                        const accessibleName = (
                            ariaLabel ||
                            labelledByText ||
                            visibleText ||
                            imageAlt ||
                            title
                        ).trim();

                        if (!accessibleName) {
                            addIssue(
                                "Button",
                                "Possible missing accessible name",
                                `Button ${index + 1}`,
                                "No accessible name was detected by this basic check.",
                                "Warning",
                                "Provide visible text or an appropriate accessible label."
                            );
                        }

                        if (button.disabled) {
                            addIssue(
                                "Button",
                                "Disabled button - review",
                                accessibleName || `Button ${index + 1}`,
                                "The button is currently disabled. This is not automatically an accessibility failure.",
                                "Info",
                                "Check whether the disabled state is expected."
                            );
                        }
                    });

                    return issues;
                }
            """)

            # ------------------------------------------------
            # CAPTURE IMAGE PREVIEWS AND HIGHLIGHTED SCREENSHOTS
            # ------------------------------------------------

            for item in elements:

                if item.get("type") != "Image":
                    continue

                item["preview_base64"] = None
                item["highlighted_page_base64"] = None

                image_index = item.get("image_index")

                if image_index is None:
                    continue

                try:
                    image = page.locator("img").nth(image_index)

                    # Check whether the image loaded successfully.
                    image_loaded = image.evaluate(
                        "(img) => img.complete && img.naturalWidth > 0"
                    )

                    if image_loaded:

                        # Capture the image itself.
                        screenshot_bytes = image.screenshot(
                            type="png",
                            timeout=5000
                        )

                        item["preview_base64"] = base64.b64encode(
                            screenshot_bytes
                        ).decode("utf-8")

                        # Bring the image into the visible browser area.
                        image.scroll_into_view_if_needed()

                        # Temporarily highlight the image.
                        image.evaluate("""
                            img => {
                                img.dataset.accesscheckOriginalOutline =
                                    img.style.outline;

                                img.dataset.accesscheckOriginalOffset =
                                    img.style.outlineOffset;

                                img.style.outline = "5px solid red";
                                img.style.outlineOffset = "4px";
                            }
                        """)

                        try:
                            # Capture the webpage with the highlighted image.
                            page_screenshot = page.screenshot(
                                type="png",
                                full_page=False
                            )

                            item["highlighted_page_base64"] = (
                                base64.b64encode(page_screenshot)
                                .decode("utf-8")
                            )

                        finally:
                            # Remove the temporary highlight.
                            image.evaluate("""
                                img => {
                                    img.style.outline =
                                        img.dataset.accesscheckOriginalOutline || "";

                                    img.style.outlineOffset =
                                        img.dataset.accesscheckOriginalOffset || "";

                                    delete img.dataset.accesscheckOriginalOutline;
                                    delete img.dataset.accesscheckOriginalOffset;
                                }
                            """)

                except Exception:
                    # Keep the finding even if screenshot capture fails.
                    item["preview_base64"] = None
                    item["highlighted_page_base64"] = None

            results.extend(elements)

            # Add image network failures.
            for failed_url in failed_image_urls:
                results.append({
                    "type": "Image",
                    "issue": "Image network failure",
                    "element": failed_url,
                    "image_url": failed_url,
                    "alt_text": None,
                    "image_status": "Failed",
                    "preview_base64": None,
                    "highlighted_page_base64": None,
                    "details": "The image request failed or returned an HTTP error.",
                    "severity": "Error",
                    "suggestion": "Check the image URL, server and access permissions."
                })

        except PlaywrightTimeoutError:
            results.append({
                "type": "Website",
                "issue": "Page loading timeout",
                "element": url,
                "details": "The website did not finish loading within 30 seconds.",
                "severity": "Warning",
                "suggestion": "Try again or check whether the website is reachable."
            })

        except Exception as error:
            results.append({
                "type": "Website",
                "issue": "Scanning error",
                "element": url,
                "details": str(error),
                "severity": "Error",
                "suggestion": "Check the URL and inspect the scanner error."
            })

        finally:
            browser.close()

    # ------------------------------------------------
    # GROUP IDENTICAL FINDINGS
    # ------------------------------------------------

    grouped = {}

    for item in results:
        key = (
            item.get("type"),
            item.get("issue"),
            item.get("element")
        )

        if key not in grouped:
            grouped[key] = {
                **item,
                "occurrences": 1
            }
        else:
            grouped[key]["occurrences"] += 1

    results = list(grouped.values())

    return results
