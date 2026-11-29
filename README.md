# Smart Library Digital Twin

A local circulation desk and Class Set Planner for the 25DS302 Python Programming microproject. Staff can search the catalog, add copies, import CSV files, and issue or return books. The planner shows how many readers can receive every book on a reading list and how much of a shortage returns could cover.

## Run locally

Use Python 3.9 or later. The server uses the Python standard library, and the interface runs in your browser.

- **Windows demo:** Double-click **Start Library.cmd**. On first launch it creates a local SQLite database from the 2,700 Project Gutenberg catalog records in `starter.csv`.
- **Windows personal library:** Double-click **Start My Library.cmd** to start a separate, empty catalog.
- **macOS or Linux:** Run `python3 library.py --open` in the project folder. For an empty catalog, run `python3 library.py --empty --db holdings.sqlite3 --port 8766 --open`.

Keep the launcher running while using the desk. Press Ctrl+C in its window to stop the server. Your database stays on your computer between sessions. The **Guide** link in the app explains the code and workflows.

## Try the planner

Register two copies of one title and one copy of a second title. In the planner, select both titles for two readers. One reader can receive the complete list. Issue the only copy of the second title and refresh stock. The number of complete sets drops to zero.

## Team

Jonathan D (full-stack development), Aishwarya Benn, Aditya Tiwari, and Naman Singh Kurrey.

Starter metadata comes from the [Project Gutenberg catalog](https://www.gutenberg.org/ebooks/offline_catalogs.html). Each library supplies its own physical holdings.
