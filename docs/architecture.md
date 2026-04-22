# Architecture

## 1. System Overview
Django-based multi-source chatbot implementing a Retrieval-Augmented Generation (RAG) architecture. The system ingests documents, generates semantic embeddings using SentenceTransformers, and restricts query context using strict Role-Based Access Control (RBAC) enforced at both the application and retrieval layers.

## 2. Components
*   **`apps.accounts`**: Manages user authentication and role assignments.
*   **`apps.chat`**: Coordinates the RAG pipeline. Exposes interfaces for user queries, orchestrates context retrieval, interfaces with the LLM, and persists chat history.
*   **`apps.sources`**: Handles the data ingestion pipeline. It parses source files, handles chunking, and interfaces with the embedding model to index documents.

## 3. Data Flow
1.  **User**: Submits a query via the chat interface.
2.  **Django View**: Validates the request, enforces application-level RBAC, and forwards the payload.
3.  **RAG Service**: Invokes retrieval service, which generates query embeddings.
4.  **Retrieval**: Queries the vector store for semantically similar chunks, enforcing retrieval-layer RBAC to only return context the user is authorized to access.
5.  **LLM**: Constructs a prompt combining the user query and the retrieved context, then queries the external LLM.
6.  **Response**: The generated answer is saved to the relational database and returned to the user.

## 4. Storage
*   **MySQL**: Relational storage for `conversations`, `messages`, `sources`, and core application metadata.
*   **ChromaDB**: Local vector database for storing SentenceTransformers embeddings and executing similarity searches.

## 5. Diagram
```text
+--------+     +-------------+     +---------------+
|  User  | --> | Django View | --> | apps.accounts |
+--------+     +-------------+     |  (Auth/RBAC)  |
                      |            +---------------+
                      v
               +-------------+
               | RAG Service |
               | (apps.chat) |
               +-------------+
                 |         |
                 v         v
      +--------------+   +-----+
      |  Retrieval   |   | LLM |
      | (RBAC Aware) |   +-----+
      +--------------+
             |
             v
        +----------+       +---------------------+
        | ChromaDB |       |        MySQL        |
        +----------+       | (Convos & Sources)  |
                           +---------------------+
                                     ^
                                     |
+------------------+                 |
|   apps.sources   | ----------------+
|   (Ingestion)    | 
+------------------+
```
