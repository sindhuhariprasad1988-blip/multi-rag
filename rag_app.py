"""Multi-PDF RAG app with sources (Week 2 Day 4).

Run:  streamlit run rag_app.py
Key:  read from the OPENAI_API_KEY environment variable.
Note: uses Google Gemini (free tier) through its OpenAI-compatible endpoint,
      so the LangChain OpenAI classes work unchanged.
"""
import os
import tempfile

import streamlit as st
from langchain_community.document_loaders import PyPDFLoader
from langchain_community.vectorstores import FAISS
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150
TOP_K = 5

st.set_page_config(page_title="Multi-PDF RAG", page_icon="📚")
st.title("📚 Ask questions across your PDFs")

if not os.environ.get("OPENAI_API_KEY"):
    st.error("Set the OPENAI_API_KEY environment variable first.")
    st.stop()

embeddings = OpenAIEmbeddings(
    model="gemini-embedding-001",
    base_url=GEMINI_URL,
    check_embedding_ctx_length=False,  # Gemini needs plain text, not token ids
)
llm = ChatOpenAI(model="gemini-flash-latest", base_url=GEMINI_URL, temperature=0)

files = st.file_uploader("Upload PDFs", type="pdf", accept_multiple_files=True)

# Rebuild the store only when the set of uploaded files changes
names = tuple(sorted(f.name for f in files)) if files else ()
if files and st.session_state.get("indexed_files") != names:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP
    )
    chunks = []
    with st.spinner("Reading and indexing your PDFs..."):
        for f in files:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                tmp.write(f.getvalue())
                path = tmp.name
            pages = PyPDFLoader(path).load()
            os.remove(path)
            for p in pages:
                p.metadata["source"] = f.name  # real file name, not temp path
            chunks.extend(splitter.split_documents(pages))
        st.session_state.store = FAISS.from_documents(chunks, embeddings)
    st.session_state.indexed_files = names
    st.session_state.chunk_count = len(chunks)

if "store" in st.session_state:
    st.success(
        f"Uploaded: {', '.join(st.session_state.indexed_files)}  \n"
        f"Indexed {st.session_state.chunk_count} chunks."
    )

    question = st.text_input("Ask a question")
    if question:
        retriever = st.session_state.store.as_retriever(search_kwargs={"k": TOP_K})
        docs = retriever.invoke(question)

        # PyPDFLoader pages start at 0, so add 1 for the human page number
        context = "\n\n".join(
            f"[{d.metadata['source']} - page {d.metadata['page'] + 1}]\n"
            f"{d.page_content}"
            for d in docs
        )
        prompt = f"""Answer the question using ONLY the context below.
Each context block starts with its [file - page] label.
- Cite the label after every fact you use.
- If two documents disagree, do NOT pick one. Say clearly
  "These sources disagree:" and state what each one says, with its label.
- If the answer is not in the context, say you could not find it.

Context:
{context}

Question: {question}"""

        with st.spinner("Thinking..."):
            answer = llm.invoke(prompt).content

        st.markdown(f"**Q:** {question}")
        st.markdown(f"**A:** {answer}")

        # Sources, de-duplicated, in retrieval order
        seen = []
        for d in docs:
            label = f"{d.metadata['source']} - page {d.metadata['page'] + 1}"
            if label not in seen:
                seen.append(label)
        st.caption("Sources: " + " | ".join(seen))

        with st.expander("Show the retrieved chunks"):
            for d in docs:
                st.markdown(
                    f"**{d.metadata['source']} - page {d.metadata['page'] + 1}**"
                )
                st.write(d.page_content)
