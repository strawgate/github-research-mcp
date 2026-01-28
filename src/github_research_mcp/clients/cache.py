from key_value.aio.protocols.key_value import AsyncKeyValue
from key_value.aio.stores.elasticsearch import ElasticsearchStore
from key_value.aio.stores.elasticsearch.store import ElasticsearchV1CollectionSanitizationStrategy
from key_value.aio.stores.memory import MemoryStore

from github_research_mcp.clients.elasticsearch import get_elasticsearch_client


def get_cache_backend() -> AsyncKeyValue:
    if elasticsearch_client := get_elasticsearch_client():
        return ElasticsearchStore(
            elasticsearch_client=elasticsearch_client,
            index_prefix="fastmcp-response-cache",
            collection_sanitization_strategy=ElasticsearchV1CollectionSanitizationStrategy(),
        )

    return MemoryStore()
