const http = require("node:http");

const PORT = Number(process.env.PORT || 8001);
const slug = "e2e-media-gallery";

const media = [
  {
    id: "00000000-0000-4000-8000-000000000501",
    title: "نمای اصلی گالری",
    media_type: "image",
    media_url: "https://media.example.test/lead.webp",
    alt_text: "نمای اصلی یک ساختمان تاریخی",
    caption: "نمای اصلی برای بررسی دسترس‌پذیری گالری.",
    creator_name: "Test Photographer",
    rights_holder: "Test Media Lab",
    license_code: "cc0",
    attribution: "تصویر آزمایشی: Test Media Lab",
    usage_context: "web",
  },
  {
    id: "00000000-0000-4000-8000-000000000502",
    title: "جزئیات معماری",
    media_type: "illustration",
    media_url: "https://media.example.test/detail.webp",
    alt_text: "جزئیات معماری در نمای نزدیک",
    caption: "تصویر دوم با شرح مستقل.",
    creator_name: "Test Photographer",
    rights_holder: "Test Media Lab",
    license_code: "cc0",
    attribution: "تصویر آزمایشی: Test Media Lab",
    usage_context: "web",
  },
  {
    id: "00000000-0000-4000-8000-000000000503",
    title: "نقشهٔ محوطه",
    media_type: "infographic",
    media_url: "https://media.example.test/map.webp",
    alt_text: "نقشهٔ شماتیک محوطه",
    caption: "نقشهٔ تصویری آزمایشی.",
    creator_name: "Test Graphics",
    rights_holder: "Test Media Lab",
    license_code: "cc0",
    attribution: "اینفوگرافیک آزمایشی: Test Media Lab",
    usage_context: "web",
  },
  {
    id: "00000000-0000-4000-8000-000000000504",
    title: "گزارش ویدئویی",
    media_type: "video",
    media_url: "https://media.example.test/report.mp4",
    alt_text: null,
    caption: "گزارش ویدئویی همراه خبر.",
    creator_name: "Test Video Unit",
    rights_holder: "Test Media Lab",
    license_code: "cc0",
    attribution: "ویدئوی آزمایشی: Test Media Lab",
    usage_context: "web",
  },
  {
    id: "00000000-0000-4000-8000-000000000505",
    title: "گزارش صوتی",
    media_type: "audio",
    media_url: "https://media.example.test/audio.mp3",
    alt_text: null,
    caption: "نسخهٔ صوتی خبر.",
    creator_name: "Test Audio Unit",
    rights_holder: "Test Media Lab",
    license_code: "cc0",
    attribution: "صوت آزمایشی: Test Media Lab",
    usage_context: "web",
  },
  {
    id: "00000000-0000-4000-8000-000000000506",
    title: "یادداشت تکمیلی",
    media_type: "document",
    media_url: "https://media.example.test/briefing.pdf",
    alt_text: null,
    caption: "سند پیوست خبر.",
    creator_name: "Test Editorial Desk",
    rights_holder: "Test Media Lab",
    license_code: "cc0",
    attribution: "سند آزمایشی: Test Media Lab",
    usage_context: "web",
  },
];

const article = {
  id: "00000000-0000-4000-8000-000000000601",
  slug,
  title: "گزارش آزمایشی چندرسانه‌ای",
  subtitle: "آزمون گالری و پخش رسانه",
  summary: "خبر آزمایشی برای بررسی گالری تصاویر و پخش صوت و ویدئو.",
  body: "این متن برای آزمون رندر خبر چندرسانه‌ای استفاده می‌شود.\n\nگالری باید دسترس‌پذیر و با کنترل صفحه‌کلید قابل پیمایش باشد.",
  content_type: "news",
  tags: [],
  category_id: null,
  published_at: "2027-01-01T07:00:00Z",
  reporter: null,
  media_assets: media,
  version_number: 1,
  public_notice_type: null,
  public_notice: null,
  public_notice_at: null,
};

function sendJson(response, status, value) {
  response.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
  });
  response.end(JSON.stringify(value));
}

const server = http.createServer((request, response) => {
  const url = new URL(request.url, "http://127.0.0.1:" + PORT);
  if (url.pathname === "/health") {
    sendJson(response, 200, { status: "ok" });
    return;
  }
  if (request.method === "GET" && url.pathname === "/api/news/" + slug) {
    sendJson(response, 200, article);
    return;
  }
  if (request.method === "GET" && url.pathname === "/api/news/" + slug + "/timeline") {
    sendJson(response, 200, { slug, items: [] });
    return;
  }
  if (request.method === "GET" && url.pathname === "/api/news/" + slug + "/related") {
    sendJson(response, 200, []);
    return;
  }
  sendJson(response, 404, { detail: "Not found in Playwright public API fixture" });
});

server.listen(PORT, "127.0.0.1", () => {
  process.stdout.write("Playwright public API fixture listening on 127.0.0.1:" + PORT + "\n");
});
