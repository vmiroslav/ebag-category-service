# ebag-category-service

A REST service for the products and categories of an e-commerce system. It offers CRUD for both and a product search endpoint.

Built with Django 6.1, Django REST framework, django-filter and PostgreSQL 17, all running in Docker.

## Running it

```bash
cp .env-example .env
make up         # builds the image, starts Postgres and the app, applies migrations
make seed       # optional: demo categories and products (safe to run again)
make test       # search tests, with coverage
```

The API is at http://localhost:8000/api/ and the interactive docs are at http://localhost:8000/api/docs/.

## API

| Method | Path | |
|---|---|---|
| GET, POST | `/api/categories/` | list (paginated), create |
| GET, PUT, PATCH, DELETE | `/api/categories/{id}/` | |
| GET, POST | `/api/products/` | list (paginated), create |
| GET, PUT, PATCH, DELETE | `/api/products/{id}/` | |
| GET | `/api/products/search/` | search and filter, see below |

Requests take JSON. A product with an image is sent as `multipart/form-data`.

### Search

`GET /api/products/search/`. Every parameter is optional, and the ones you give are combined with AND.

| Parameter | Matches |
|---|---|
| `q` | text anywhere in the title or SKU, case-insensitive |
| `sku` | the exact SKU, case-insensitive |
| `min_price`, `max_price` | price range, inclusive at both ends |
| `category` | the category with this id, **including all of its subcategories** |
| `include_subcategories=false` | only products placed directly in `category` |
| `ordering` | `price`, `title` or `created_at`; prefix with `-` for descending |
| `page`, `page_size` | page size is 20 by default and at most 100 |

```
/api/products/search/?q=phone&category=3&min_price=10&max_price=500&ordering=-price
```

An invalid value returns `400` and says which parameter is wrong. That covers a price that isn't a number or is negative, `min_price > max_price`, a category that doesn't exist and an unknown `ordering` field. The request is never silently treated as "no filter".

## Design decisions

- **Categories form a tree.** Each category has a `parent`. A category name is unique among its siblings, and at the root as well (`nulls_distinct=False`). The API rejects cycles. Filtering by a category returns the products of its whole subtree, which is what a shop's category page shows. The subtree comes from one recursive CTE query.
- **Data integrity is enforced in the database, not only in the API.** The SKU is unique, the price can't be negative, and a category can't be its own parent. Deleting a category that still has subcategories or products returns `409 Conflict` instead of cascading.
- **SKUs are normalised.** They are stored uppercase with surrounding spaces removed, so `abc-1` and `ABC-1` are the same product and exact lookups can use the unique index.
- **Text search uses trigram indexes.** `q` is a substring match, served by `pg_trgm` GIN indexes on `UPPER(title)` and `UPPER(sku)`, so it doesn't scan the whole table as the catalogue grows.
- **Search is a separate endpoint from the list endpoint.** `/products/` stays a plain paginated list, and all filtering lives in one documented place.
- **Image files get random names.** Uploads are saved under a UUID filename, so user-supplied file names never reach the file system.

## Not in scope (next steps for production)

- **Authentication and permissions.** The API is open. The next step would be `IsAuthenticatedOrReadOnly` or staff-only writes.
- **Image file cleanup.** Deleting or replacing a product's image does not remove the old file from storage.
- **Image storage in production.** Images are served by Django only when `DEBUG` is on. Production would use object storage such as S3 or a web server.
- **Relevance ranking.** Results are ordered by date, not by how well they match `q`. Trigram similarity or full-text search with ranking would add that.
