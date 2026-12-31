# News Category Management

## Scope and status

The category management slice extends the existing `news_categories` table without replacing article/category relationships. Article records continue to reference one category through `news_articles.category_id`. Existing category IDs and slugs remain stable during the migration.

The implementation adds hierarchical categories, image metadata, an eligible newsroom section owner, SEO fields, administrative CRUD endpoints, soft deactivation, audit events, an initial Persian category catalogue and public category-page metadata/child navigation. The Next.js administration screen is available at `/admin/categories`. Its automated API/migration checks and Frontend build have passed CI.

## Data model

Migration: `backend/migrations/versions/0022_category_management.py`.

| Field | Purpose |
|---|---|
| `parent_id` | Optional self-reference for a category tree |
| `image_url` | Optional absolute HTTP(S) image URL |
| `responsible_user_id` | Optional active user responsible for the section |
| `seo_title` | Optional SEO title (max 180 characters) |
| `seo_description` | Optional SEO description (max 320 characters) |
| `updated_at` | Last category metadata update |

`DELETE` is a soft deactivation. Historical article references are preserved. A category with active children cannot be deactivated until those children are moved or deactivated. The API rejects parent cycles. A parent must exist and be active; a responsible user must be active and have the section-editor, editor-in-chief or super-admin role. Authorized managers can search eligible staff by email through `GET /api/news/categories/staff?query=...`.

## Seed catalogue

The migration adds these categories only when the corresponding slug is not already present:

| Persian name | Slug |
|---|---|
| سیاسی | `politics` |
| اقتصادی | `economy` |
| اجتماعی | `society` |
| بین‌الملل | `world` |
| فرهنگ و هنر | `culture-arts` |
| ورزش | `sports` |
| فناوری | `technology` |
| علم و دانش | `science` |
| سلامت | `health` |
| آموزش | `education` |
| محیط زیست | `environment` |
| حوادث | `incidents` |
| اقتصاد دیجیتال | `digital-economy` |
| رسانه | `media` |
| استان‌ها و مناطق | `regions` |
| گزارش ویژه | `special-report` |
| یادداشت و تحلیل | `opinion-analysis` |
| مصاحبه | `interviews` |
| چندرسانه‌ای | `multimedia` |

## API

All endpoints are under `/api/news`.

| Method and path | Access | Behavior |
|---|---|---|
| `GET /categories` | Public | Lists active categories ordered by display order and name |
| `GET /categories/manage` | editor-in-chief, super-admin | Lists active and inactive categories with administrative metadata |
| `POST /categories` | editor-in-chief, super-admin | Creates a category |
| `PATCH /categories/{category_id}` | editor-in-chief, super-admin | Updates only supplied fields |
| `DELETE /categories/{category_id}` | editor-in-chief, super-admin | Soft-deactivates a category |

Create accepts `name`, `slug`, `description`, `parent_id`, `image_url`, `responsible_user_id`, `seo_title`, `seo_description` and `display_order`. Update supports those fields and `is_active`. Slugs must match lowercase ASCII URL syntax and are unique. Image URLs are validated as absolute HTTP(S) URLs.

The public category response does not expose the responsible user ID or internal active-state metadata. The management response includes them for authorized newsroom staff.

## Frontend

- Route: `/admin/categories`
- Component: `frontend/components/category-manager.tsx`
- API client: `frontend/lib/api.ts`
- Newsroom entry point: `/newsroom`

The page provides create/edit/soft-deactivate/reactivate forms, parent selection, description, image URL, section-owner ID, SEO title/description and display order. Inactive categories remain editable and can be reactivated through the same permission-checked PATCH endpoint. The catalogue displays image, assigned owner identifier and SEO metadata. Backend authorization remains authoritative; hiding the navigation link is not a security control.

## Security and integrity

- Writes require editor-in-chief or super-admin role checks in the backend.
- Create/update/deactivate actions emit audit events.
- Parent references must point to an existing active category.
- Self-parenting and indirect cycles are rejected.
- Active parents cannot be deactivated while they have active children.
- Deactivation preserves existing article references and category records.

## Verification

Automated API coverage is in `backend/tests/test_categories.py`. Migration upgrade/downgrade is exercised by the existing CI workflow. Do not mark requirement 36.1 complete until the current CI run passes and the public category pages consume the new category metadata with responsive/accessibility checks.
