# Assets Directory

This directory contains image assets for the Card Inventory System.

## Logo Files

The following logo files are used on the main landing page:

- **HW_white_on_blue.png**: Hancock Whitney logo (white on blue background) for dark theme
- **HW_blue_on_white.png**: Hancock Whitney logo (blue on white background) for light theme

These files are referenced in `app.py` via the `logo_utils.py` module for theme-aware display.

## Theme-Aware Logo Display

The application automatically displays the correct logo based on the active Streamlit theme:

- **Light Theme**: Shows `HW_blue_on_white.png` (blue logo on white background)
- **Dark Theme**: Shows `HW_white_on_blue.png` (white logo on blue background)
- **System Theme (Auto)**: Uses CSS media queries to automatically display the appropriate logo based on the user's OS/browser theme preference, and switches dynamically when the system theme changes

The theme detection is handled by `logo_utils.display_theme_aware_logo()` which:
- Reads the Streamlit theme configuration via `st.get_option("theme.base")`
- For explicit light/dark themes, displays the appropriate logo directly
- For system/auto theme, embeds both logos in HTML with CSS `prefers-color-scheme` media queries for automatic switching
- Ensures no layout jitter or double-logo flash during rendering

## Current Status

The current logo files are placeholder images (solid color backgrounds). To use the actual Hancock Whitney logos:

1. Obtain the official HW_white_on_blue.png and HW_blue_on_white.png logo files
2. Replace the placeholder files in this `/assets` directory
3. Ensure the filenames match exactly as listed above
4. Recommended dimensions: 200x200 pixels or larger (will be scaled to width=200 in the app)
5. The theme-aware display will automatically work with your new logo files
