import os
from openai import OpenAI
import weaviate
import weaviate.classes.config as wc
import weaviate.classes.init as wvc
from weaviate.classes.init import Auth
from config.config import Config
import uuid

config = Config()
openai_client = OpenAI(api_key=config.OPEN_AI_KEY)


def connect_weaviate():
    cloud_url = config.WEAVIATE_CLOUD_BASE_URL or config.WEAVIATE_BASE_URL
    cloud_key = config.WEAVIATE_CLOUD_API_KEY or config.WEAVIATE_API_KEY
    if cloud_url and cloud_key:
        print("🌐 Connecting to Weaviate Cloud...")
        client = weaviate.connect_to_weaviate_cloud(
            cluster_url=cloud_url,
            auth_credentials=Auth.api_key(cloud_key),
            headers={"X-OpenAI-Api-Key": config.OPEN_AI_KEY},
            skip_init_checks=True
        )
        print("✅ Connected to Weaviate Cloud.")
    else:
        print("🏠 Connecting to local Weaviate...")
        client = weaviate.connect_to_local(
            host="127.0.0.1",
            port=8080,
            grpc_port=50051,
            additional_config=wvc.AdditionalConfig(timeout=wvc.Timeout(init=30, query=60, insert=120)),
            skip_init_checks=True
        )
        print("✅ Connected to local Weaviate.")
    return client


def chunk_text(text, chunk_size=300):
    words = text.split()
    return [" ".join(words[i:i + chunk_size]) for i in range(0, len(words), chunk_size)]


def ingest_knowledge(client):
    if not client.collections.exists("KnowledgeChunk"):
        print("📦 Creating KnowledgeChunk collection...")
        client.collections.create(
            name="KnowledgeChunk",
            vectorizer_config=wc.Configure.Vectorizer.none(),
            properties=[
                wc.Property(name="text", data_type=wc.DataType.TEXT),
                wc.Property(name="source", data_type=wc.DataType.TEXT),
            ]
        )
        print("✅ Collection created.")
    else:
        print("ℹ️ KnowledgeChunk collection already exists.")

    collection = client.collections.get("KnowledgeChunk")
    kb_dir = "./knowledge_base"

    if not os.path.exists(kb_dir):
        print(f"🛑 Knowledge base directory '{kb_dir}' not found.")
        return

    total_ingested = 0
    for filename in os.listdir(kb_dir):
        if filename.endswith(".md"):
            filepath = os.path.join(kb_dir, filename)
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()

            for chunk in chunk_text(content, chunk_size=300):
                embedding = openai_client.embeddings.create(
                    model="text-embedding-3-small",
                    input=chunk
                ).data[0].embedding

                collection.data.insert(
                    properties={"text": chunk, "source": filename},
                    vector=embedding,
                    uuid=str(uuid.uuid4())
                )
                total_ingested += 1

    print(f"✨ Done! Ingested {total_ingested} chunks.")


if __name__ == "__main__":
    client = None
    try:
        client = connect_weaviate()
        ingest_knowledge(client)
    except Exception as e:
        print(f"🔴 Error: {e}")
    finally:
        if client:
            client.close()
            print("🔌 Connection closed.")