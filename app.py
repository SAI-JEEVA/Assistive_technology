
import base64
import streamlit as st
import pandas as pd

from scanner import scan_website


# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="AccessCheck",
    page_icon="♿",
    layout="wide"
)


# --------------------------------------------------
# SESSION STATE
# --------------------------------------------------

if "scan_results" not in st.session_state:
    st.session_state.scan_results = None

if "scanned_url" not in st.session_state:
    st.session_state.scanned_url = ""


# --------------------------------------------------
# DASHBOARD HEADER
# --------------------------------------------------

st.title("♿ AccessCheck")
st.subheader("Website Accessibility Dashboard")

st.write(
    "Enter a website URL to find broken images "
    "and potential accessibility problems."
)


# --------------------------------------------------
# WEBSITE SCAN FORM
# --------------------------------------------------

with st.form("website_scan"):

    website_url = st.text_input(
        "Website URL",
        value=st.session_state.scanned_url,
        placeholder="https://example.com"
    )

    scan_button = st.form_submit_button(
        "Scan Website",
        type="primary"
    )


if scan_button:

    if not website_url.strip():
        st.error("Please enter a website URL.")

    else:
        try:
            with st.spinner("Scanning website. Please wait..."):

                new_results = scan_website(website_url)

                st.session_state.scan_results = new_results
                st.session_state.scanned_url = website_url

            st.success("Website scan completed!")

        except Exception as error:
            st.error(f"Could not scan website: {error}")


# --------------------------------------------------
# DISPLAY SAVED SCAN RESULTS
# --------------------------------------------------

if st.session_state.scan_results is not None:

    results = st.session_state.scan_results

    st.markdown("## Scan Summary")

    if results:

        df = pd.DataFrame(results)

        # Summary counts
        total_issues = len(df)

        image_issues = len(
            df[df["type"] == "Image"]
        )

        button_issues = len(
            df[df["type"] == "Button"]
        )

        wcag_issues = len(
            df[df["type"] == "WCAG"]
        )

        website_issues = len(
            df[df["type"] == "Website"]
        )

        col1, col2, col3, col4, col5 = st.columns(5)

        col1.metric("Total findings", total_issues)
        col2.metric("Image findings", image_issues)
        col3.metric("Button findings", button_issues)
        col4.metric("WCAG findings", wcag_issues)
        col5.metric("Website errors", website_issues)


        # --------------------------------------------------
        # ACCESSIBILITY ANALYTICS
        # --------------------------------------------------

        st.markdown("## Accessibility Analytics")

        chart_col1, chart_col2 = st.columns(2)

        # Severity distribution for WCAG findings
        with chart_col1:

            st.markdown("### WCAG Severity Distribution")

            wcag_df = df[df["type"] == "WCAG"].copy()

            if not wcag_df.empty:

                severity_counts = (
                    wcag_df["severity"]
                    .fillna("Unknown")
                    .value_counts()
                )

                st.bar_chart(
                    severity_counts,
                    x_label="Severity",
                    y_label="Number of findings"
                )

            else:
                st.info("No WCAG findings available.")

        # Finding categories
        with chart_col2:

            st.markdown("### Findings by Category")

            category_counts = (
                df["type"]
                .value_counts()
            )

            st.bar_chart(
                category_counts,
                x_label="Element category",
                y_label="Number of findings"
            )

        # Most frequently reported WCAG rules
        st.markdown("### Most Frequently Reported WCAG Rules")

        if not wcag_df.empty and "rule_id" in wcag_df.columns:

            rule_counts = (
                wcag_df["rule_id"]
                .dropna()
                .value_counts()
                .head(10)
            )

            st.bar_chart(
                rule_counts,
                x_label="WCAG rule",
                y_label="Number of findings"
            )


        # --------------------------------------------------
        # IMAGE GALLERY
        # --------------------------------------------------

        st.markdown("## 🖼️ Image Gallery")

        st.write(
            "Inspect the images that have accessibility findings. "
            "Select an image to see its preview and related issues."
        )

        image_df = df[df["type"] == "Image"].copy()

        if not image_df.empty:

            # Combine multiple findings belonging to the same image.
            image_records = {}

            for _, row in image_df.iterrows():

                image_index = row.get("image_index")
                image_url = row.get("image_url") or row.get("element", "")

                if pd.notna(image_index):
                    image_key = f"image-{image_index}"
                else:
                    image_key = f"url-{image_url}"

                if image_key not in image_records:

                    image_records[image_key] = {
                        "image_url": image_url,
                        "alt_text": row.get("alt_text"),
                        "image_status": row.get("image_status", "Unknown"),
                        "preview_base64": row.get("preview_base64"),
                        "highlighted_page_base64": row.get(
                            "highlighted_page_base64"
                        ),
                        "issues": [],
                        "suggestions": [],
                        "html": row.get("html", "")
                    }

                image_records[image_key]["issues"].append(
                    row.get("issue", "Image finding")
                )

                suggestion = row.get("suggestion", "")

                if (
                    suggestion
                    and suggestion not in image_records[image_key]["suggestions"]
                ):
                    image_records[image_key]["suggestions"].append(
                        suggestion
                    )

                # Keep an image preview if another finding has one.
                if not image_records[image_key]["preview_base64"]:
                    image_records[image_key]["preview_base64"] = row.get(
                        "preview_base64"
                    )

                # Keep a highlighted screenshot if another finding has one.
                if not image_records[image_key]["highlighted_page_base64"]:
                    image_records[image_key]["highlighted_page_base64"] = (
                        row.get("highlighted_page_base64")
                    )

            image_items = list(image_records.items())

            # Dropdown for selecting an image.
            selected_image_number = st.selectbox(
                "Select an image to inspect",
                range(len(image_items)),
                format_func=lambda i: (
                    f"Image {i + 1} — "
                    f"{', '.join(image_items[i][1]['issues'])}"
                ),
                key="image_gallery_select"
            )

            selected_image_key, selected_image = image_items[
                selected_image_number
            ]

            # Show image preview and details side by side.
            preview_col, details_col = st.columns([1, 2])

            with preview_col:

                st.markdown("### Image Preview")

                preview_data = selected_image["preview_base64"]

                if isinstance(preview_data, str) and preview_data:

                    try:
                        image_bytes = base64.b64decode(preview_data)

                        st.image(
                            image_bytes,
                            caption="Captured webpage image",
                            use_container_width=True
                        )

                    except Exception:
                        st.warning(
                            "The image preview could not be displayed."
                        )

                else:
                    st.warning(
                        "No preview available. The image may be broken, "
                        "missing, or unavailable for capture."
                    )

            with details_col:

                st.markdown("### Image Details")

                st.write(
                    "**Image status:**",
                    selected_image["image_status"]
                )

                alt_text = selected_image["alt_text"]

                if alt_text is None or pd.isna(alt_text):
                    alt_text = "No alt attribute"

                elif str(alt_text).strip() == "":
                    alt_text = "Empty alt text"

                st.write("**Alt text:**", alt_text)

                st.write("**Image URL:**")

                if selected_image["image_url"]:
                    st.code(
                        str(selected_image["image_url"]),
                        language="text"
                    )
                else:
                    st.write("No image URL available.")

                st.write("**Detected issues:**")

                for issue in dict.fromkeys(selected_image["issues"]):
                    st.warning(issue)

                st.write("**Suggested fixes:**")

                for suggestion in dict.fromkeys(
                    selected_image["suggestions"]
                ):
                    st.write(f"- {suggestion}")


            # --------------------------------------------------
            # HIGHLIGHTED WEBPAGE SCREENSHOT
            # --------------------------------------------------

            st.markdown("### 🔍 Image Location on Website")

            highlighted_image = selected_image.get(
                "highlighted_page_base64"
            )

            if isinstance(highlighted_image, str) and highlighted_image:

                try:
                    highlighted_bytes = base64.b64decode(
                        highlighted_image
                    )

                    st.image(
                        highlighted_bytes,
                        caption=(
                            "The red outline identifies the selected "
                            "image on the webpage."
                        ),
                        use_container_width=True
                    )

                except Exception:
                    st.warning(
                        "Highlighted screenshot could not be displayed."
                    )

            else:
                st.info(
                    "A highlighted webpage screenshot is not available "
                    "for this image."
                )


            # --------------------------------------------------
            # IMAGE HTML
            # --------------------------------------------------

            if selected_image["html"]:

                with st.expander("View image HTML"):

                    st.code(
                        selected_image["html"],
                        language="html"
                    )

        else:
            st.info("No image findings were detected.")


        # --------------------------------------------------
        # FILTER FINDINGS
        # --------------------------------------------------

        st.markdown("## Detected Issues")

        selected_type = st.selectbox(
            "Filter by element",
            ["All", "Image", "Button", "WCAG", "Website"],
            key="issue_filter"
        )

        if selected_type == "All":
            displayed_df = df.copy()
        else:
            displayed_df = df[
                df["type"] == selected_type
            ].copy()

        # Hide screenshot data from the findings table.
        table_df = displayed_df.drop(
            columns=[
                "preview_base64",
                "highlighted_page_base64"
            ],
            errors="ignore"
        )

        st.dataframe(
            table_df,
            use_container_width=True,
            hide_index=True
        )


        # --------------------------------------------------
        # ISSUE DETAILS
        # --------------------------------------------------

        if not displayed_df.empty:

            st.markdown("## Issue Details")

            displayed_df = displayed_df.reset_index(drop=True)

            issue_indices = list(range(len(displayed_df)))

            selected_index = st.selectbox(
                "Select an issue to inspect",
                issue_indices,
                format_func=lambda i: (
                    f"{displayed_df.iloc[i]['type']} | "
                    f"{displayed_df.iloc[i]['issue']} | "
                    f"{displayed_df.iloc[i]['element']}"
                ),
                key="issue_details_select"
            )

            selected_issue = displayed_df.iloc[selected_index]

            with st.container(border=True):

                st.subheader(selected_issue["issue"])

                st.write(
                    "**Element type:**",
                    selected_issue["type"]
                )

                st.write(
                    "**Severity:**",
                    selected_issue.get("severity", "Not specified")
                )

                st.write(
                    "**Location / CSS selector:**",
                    selected_issue["element"]
                )

                st.write(
                    "**Explanation:**",
                    selected_issue.get(
                        "details",
                        "No details available"
                    )
                )

                st.write(
                    "**Suggested fix:**",
                    selected_issue.get(
                        "suggestion",
                        "Review this element manually."
                    )
                )

                # HTML element details
                html_code = selected_issue.get("html", "")

                if isinstance(html_code, str) and html_code:

                    st.markdown("### HTML Element")

                    st.code(
                        html_code,
                        language="html"
                    )

                # WCAG rule details
                rule_id = selected_issue.get("rule_id", "")

                if isinstance(rule_id, str) and rule_id:

                    st.markdown("### WCAG Rule")

                    st.write("Rule ID:", rule_id)

                    st.write(
                        "WCAG criteria:",
                        selected_issue.get("wcag_tags", "")
                    )

                    help_url = selected_issue.get("help_url", "")

                    if isinstance(help_url, str) and help_url:

                        st.markdown(
                            f"[Read axe-core guidance]({help_url})"
                        )


                # --------------------------------------------------
                # WCAG SUCCESS CRITERION EXPLANATIONS
                # --------------------------------------------------

                wcag_explanations = {
                    "color-contrast": {
                        "criterion": "1.4.3",
                        "name": "Contrast (Minimum)",
                        "level": "AA",
                        "explanation": (
                            "Text and images of text must have sufficient "
                            "contrast against their background."
                        ),
                        "fix": (
                            "Adjust the foreground or background colours "
                            "to achieve at least 4.5:1 contrast for normal "
                            "text or 3:1 for large text."
                        )
                    },

                    "image-alt": {
                        "criterion": "1.1.1",
                        "name": "Non-text Content",
                        "level": "A",
                        "explanation": (
                            "Meaningful images must have text alternatives "
                            "that communicate their information or purpose."
                        ),
                        "fix": (
                            "Add meaningful alt text to informative images. "
                            "Use alt='' for decorative images."
                        )
                    },

                    "button-name": {
                        "criterion": "4.1.2",
                        "name": "Name, Role, Value",
                        "level": "A",
                        "explanation": (
                            "User interface components must expose their "
                            "name, role and state to assistive technologies."
                        ),
                        "fix": (
                            "Give buttons an accessible name using visible "
                            "text, aria-label or an appropriate label."
                        )
                    },

                    "link-name": {
                        "criterion": "2.4.4",
                        "name": "Link Purpose (In Context)",
                        "level": "A",
                        "explanation": (
                            "The purpose of each link should be understandable "
                            "from its text or surrounding context."
                        ),
                        "fix": (
                            "Use descriptive link text that explains "
                            "the destination or purpose."
                        )
                    }
                }

                # Display explanation for recognised rules
                if rule_id in wcag_explanations:

                    explanation = wcag_explanations[rule_id]

                    st.markdown("### WCAG Success Criterion")

                    st.success(
                        f"WCAG {explanation['criterion']} - "
                        f"{explanation['name']} "
                        f"(Level {explanation['level']})"
                    )

                    st.write(
                        "**What does this mean?**",
                        explanation["explanation"]
                    )

                    st.write(
                        "**How can it be fixed?**",
                        explanation["fix"]
                    )

                elif selected_issue["type"] == "WCAG":

                    st.info(
                        "A specific WCAG explanation is not yet "
                        "configured for this rule. Please review "
                        "the axe-core guidance above."
                    )

        else:
            st.info("No findings match this filter.")


        # --------------------------------------------------
        # DOWNLOAD CSV REPORT
        # --------------------------------------------------

        csv_df = df.drop(
            columns=[
                "preview_base64",
                "highlighted_page_base64"
            ],
            errors="ignore"
        )

        csv = csv_df.to_csv(index=False).encode("utf-8")

        st.download_button(
            label="Download Report (CSV)",
            data=csv,
            file_name="accessibility_report.csv",
            mime="text/csv",
            key="download_report"
        )

    else:
        st.success("No issues were detected by the current checks.")

else:
    st.info("Enter a website URL and click Scan Website to begin.")


# --------------------------------------------------
# FOOTER
# --------------------------------------------------

st.divider()

st.caption(
    "AccessCheck is an automated accessibility screening tool. "
    "A clean report does not guarantee WCAG compliance."
)
