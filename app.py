"""
Gutenberg Word Cloud Maker - Streamlit version
Run locally with:  streamlit run app.py
"""

# ------------------------------------------------------------------
# 1. IMPORTS  (same tools as the Colab notebook, plus streamlit)
# ------------------------------------------------------------------
import io                                   # lets us build a PNG file in memory
import re                                   # regular expressions (pattern finding)
from collections import Counter             # counts words

import requests                             # talks to websites
import streamlit as st                      # the web-app framework
from matplotlib.figure import Figure        # for the bar chart
from wordcloud import WordCloud, STOPWORDS  # the word cloud drawer

# ------------------------------------------------------------------
# 2. PAGE SETTINGS  (must be the first Streamlit command)
# ------------------------------------------------------------------
st.set_page_config(page_title="Gutenberg Word Cloud", page_icon="☁️", layout="wide")


# ------------------------------------------------------------------
# 3. HELPER FUNCTIONS  (almost identical to the notebook)
# ------------------------------------------------------------------
def get_with_retry(url, params=None, timeout=30, tries=2):
    """Visit a web address. If it fails, try once more before giving up."""
    last_error = None
    for _ in range(tries):
        try:
            response = requests.get(url, params=params, timeout=timeout)
            return response
        except requests.RequestException as error:
            last_error = error
    raise last_error


# @st.cache_data = "remember the answer".
# Streamlit re-runs this whole file on EVERY click. Without caching we would
# re-download the book every time you move a slider. With caching, the same
# inputs give the stored answer instantly. ttl=3600 -> forget after 1 hour.
@st.cache_data(ttl=3600, show_spinner=False)
def search_books(query, max_results=25):
    """Search Gutenberg through the Gutendex API. Empty query = popular books."""
    response = get_with_retry("https://gutendex.com/books", params={"search": query})
    response.raise_for_status()
    data = response.json()

    books = []
    for book in data["results"][:max_results]:
        authors = ", ".join(a["name"] for a in book["authors"]) or "Unknown"
        books.append({"id": book["id"], "title": book["title"], "author": authors})
    return books


@st.cache_data(ttl=3600, show_spinner=False)
def get_book_text(book_id):
    """Download the plain-text version of a Gutenberg book by its ID."""
    urls = [
        f"https://www.gutenberg.org/cache/epub/{book_id}/pg{book_id}.txt",
        f"https://www.gutenberg.org/files/{book_id}/{book_id}-0.txt",
        f"https://www.gutenberg.org/files/{book_id}/{book_id}.txt",
    ]
    for url in urls:
        try:
            r = requests.get(url, timeout=60)
            if r.status_code == 200:
                return r.content.decode("utf-8", errors="ignore").lstrip("\ufeff")
        except requests.RequestException:
            continue
    raise ValueError(f"Could not download a text version of book {book_id}.")


def remove_gutenberg_boilerplate(text):
    """Cut away the legal text before the START marker and after the END marker."""
    start = re.search(r"\*\*\*\s*START OF.*?\*\*\*", text, re.IGNORECASE | re.DOTALL)
    if start:
        text = text[start.end():]
    end = re.search(r"\*\*\*\s*END OF", text, re.IGNORECASE)
    if end:
        text = text[:end.start()]
    return text


def get_words(text, extra_stopwords=(), min_length=3):
    """Return a cleaned list of meaningful lowercase words."""
    stop = set(STOPWORDS) | {w.lower() for w in extra_stopwords}
    stop |= {"chapter", "mr", "mrs", "said", "one", "will", "would", "could",
             "thou", "thy", "thee", "hath", "upon", "shall"}
    words = re.findall(r"[a-z']+", text.lower())
    words = [w.strip("'") for w in words]
    return [w for w in words if len(w) >= min_length and w not in stop]


def make_wordcloud(words, max_words, background, colormap):
    """Build the WordCloud picture. Returns (picture, counts)."""
    counts = Counter(words)
    wc = WordCloud(width=1000, height=500, background_color=background,
                   max_words=max_words, colormap=colormap).generate_from_frequencies(counts)
    return wc, counts


def make_bar_chart(counts, n=15):
    """Return a matplotlib bar-chart figure of the n most common words."""
    top = counts.most_common(n)
    labels = [w for w, _ in top][::-1]       # reversed so the biggest is on top
    values = [c for _, c in top][::-1]
    fig = Figure(figsize=(6, 5))             # Figure() is the safe way inside web apps
    ax = fig.subplots()
    ax.barh(labels, values)
    ax.set_xlabel("Times used")
    ax.set_title(f"Top {n} words")
    fig.tight_layout()
    return fig


# ------------------------------------------------------------------
# 4. THE PAGE ITSELF
# In Streamlit, every st.something(...) line draws something on the page,
# from top to bottom, in the order you write it.
# ------------------------------------------------------------------
st.title("☁️ Gutenberg Word Cloud Maker")
st.caption("Pick any book from Project Gutenberg and see its most-used words.")

# --- Sidebar: all the controls live here (the "with" block = "put these inside the sidebar")
with st.sidebar:
    st.header("1. Find a book")
    query = st.text_input("Search title or author",
                          placeholder="e.g. Sherlock Holmes (empty = popular books)")
    manual_id = st.number_input("...or type a Gutenberg book ID",
                                min_value=0, value=0, step=1,
                                help="Leave 0 to use the search results instead.")

    st.header("2. Style your cloud")
    max_words = st.slider("Max words", 20, 400, 150, step=10)
    colormap = st.selectbox("Colors", ["viridis", "plasma", "inferno", "magma", "cool",
                                       "autumn", "Blues", "Greens", "Reds", "Set2"])
    background = st.selectbox("Background", ["white", "black"])
    min_length = st.slider("Minimum word length", 2, 8, 3)
    ignore_text = st.text_input("Words to hide (comma separated)",
                                placeholder="e.g. elizabeth, darcy")

# --- Step A: get the list of books (or use the typed ID)
if manual_id > 0:
    book_id = int(manual_id)
    title = f"Book #{book_id}"
else:
    try:
        books = search_books(query.strip())
    except Exception as error:
        st.error(f"Search failed (Gutendex may be slow or busy). Try again in a minute.\n\n{error}")
        st.stop()                                   # stop drawing the rest of the page

    if not books:
        st.warning("No books found. Try different words.")
        st.stop()

    labels = {b["id"]: f"{b['title']} — {b['author']}" for b in books}
    # selectbox shows the labels but gives back the ID the user picked
    book_id = st.selectbox("Choose a book", options=list(labels),
                           format_func=lambda book_id: labels[book_id])
    title = labels[book_id]

# --- Step B: download and clean the text
with st.spinner(f"Downloading “{title}” ..."):
    try:
        raw_text = get_book_text(book_id)
    except Exception as error:
        st.error(str(error))
        st.stop()

text = remove_gutenberg_boilerplate(raw_text)
extra_words = [w.strip() for w in ignore_text.split(",") if w.strip()]
words = get_words(text, extra_words, min_length)

if not words:
    st.warning("No words left to show. Try lowering the minimum word length.")
    st.stop()

# --- Step C: draw the results
wc, counts = make_wordcloud(words, max_words, background, colormap)

st.subheader(title)
col1, col2 = st.columns(2)
col1.metric("Words kept", f"{len(words):,}")
col2.metric("Different words", f"{len(counts):,}")

left, right = st.columns([3, 2])           # left column is wider than the right
with left:
    st.image(wc.to_array(), caption="Word cloud")

    # Turn the picture into PNG bytes so the user can download it
    buffer = io.BytesIO()
    wc.to_image().save(buffer, format="PNG")
    st.download_button("📥 Download PNG", data=buffer.getvalue(),
                       file_name="wordcloud.png", mime="image/png")
with right:
    st.pyplot(make_bar_chart(counts))
