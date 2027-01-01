const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export type ApiUser = {
  id: string;
  email: string;
  role: string;
  is_active: boolean;
};

type TokenResponse = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: ApiUser;
};

export type MfaChallenge = {
  mfa_required: true;
  challenge_token: string;
  expires_in: number;
};

export type LoginResult = { user: ApiUser } | MfaChallenge;

let accessToken: string | null = null;
let refreshInFlight: Promise<ApiUser> | null = null;

export class ApiError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message);
    this.name = "ApiError";
  }
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const prefix = name + "=";
  const item = document.cookie.split("; ").find((cookie) => cookie.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : null;
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const message = typeof body.detail === "string" ? body.detail : "Request failed";
    throw new ApiError(response.status, message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  if (accessToken) headers.set("Authorization", "Bearer " + accessToken);

  const response = await fetch(API_BASE + path, {
    ...init,
    headers,
    credentials: "include",
  });
  return parseResponse<T>(response);
}


async function requestText(path: string): Promise<string> {
  const headers = new Headers();
  if (accessToken) headers.set("Authorization", "Bearer " + accessToken);
  const response = await fetch(API_BASE + path, {
    method: "GET",
    headers,
    credentials: "include",
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const message = typeof body.detail === "string" ? body.detail : "Request failed";
    throw new ApiError(response.status, message);
  }
  return response.text();
}

export async function register(email: string, password: string): Promise<ApiUser> {
  return request<ApiUser>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export async function login(email: string, password: string): Promise<LoginResult> {
  const result = await request<TokenResponse | MfaChallenge>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  if ("challenge_token" in result) return result;
  accessToken = result.access_token;
  return { user: result.user };
}

export async function completeMfaLogin(
  challengeToken: string,
  code: string,
): Promise<ApiUser> {
  const result = await request<TokenResponse>("/api/auth/login/mfa", {
    method: "POST",
    body: JSON.stringify({ challenge_token: challengeToken, code }),
  });
  accessToken = result.access_token;
  return result.user;
}

type BrowserLockManager = {
  request<T>(name: string, callback: () => Promise<T>): Promise<T>;
};

function withSessionRotationLock<T>(callback: () => Promise<T>): Promise<T> {
  const lockManager = typeof navigator !== "undefined"
    ? (navigator as Navigator & { locks?: BrowserLockManager }).locks
    : undefined;
  // Web Locks coordinate refresh/logout across tabs in the same origin. On
  // browsers without Web Locks, the in-runtime promise below is still used.
  return lockManager
    ? lockManager.request("newsroom-auth-session-rotation", callback)
    : callback();
}

async function performRefresh(): Promise<ApiUser> {
  const csrf = readCookie("csrf_token");
  if (!csrf) throw new ApiError(403, "CSRF token is unavailable; sign in again");
  const result = await request<TokenResponse>("/api/auth/refresh", {
    method: "POST",
    headers: { "X-CSRF-Token": csrf },
  });
  accessToken = result.access_token;
  return result.user;
}

export function refreshAccessToken(): Promise<ApiUser> {
  // Refresh-token rotation is single-use. Coalesce calls in this runtime and
  // take an origin-wide Web Lock before reading cookies and sending the request.
  if (refreshInFlight) return refreshInFlight;

  let pending: Promise<ApiUser>;
  pending = withSessionRotationLock(performRefresh).finally(() => {
    if (refreshInFlight === pending) refreshInFlight = null;
  });

  refreshInFlight = pending;
  return pending;
}

export async function logout(): Promise<void> {
  // Let an in-flight refresh finish, then serialize logout with other tabs
  // before reading the current CSRF cookie and revoking the rotated session.
  if (refreshInFlight) {
    try {
      await refreshInFlight;
    } catch {
      // Logout must still attempt to clear/revoke whatever session remains.
    }
  }

  return withSessionRotationLock(async () => {
    const csrf = readCookie("csrf_token");
    if (!csrf) {
      accessToken = null;
      return;
    }
    try {
      await request<void>("/api/auth/logout", {
        method: "POST",
        headers: { "X-CSRF-Token": csrf },
      });
    } finally {
      accessToken = null;
    }
  });
}

export async function getCurrentUser(): Promise<ApiUser> {
  return request<ApiUser>("/api/auth/me");
}

export async function getMyRoles(): Promise<string[]> {
  return request<string[]>("/api/auth/me/roles");
}

export function clearInMemoryAccessToken(): void {
  accessToken = null;
}



export type MediaType = "image" | "video" | "audio" | "document" | "illustration" | "infographic" | "other";
export type MediaLicenseCode = "public_domain" | "cc0" | "cc_by_4_0" | "cc_by_sa_4_0" | "cc_by_nc_4_0" | "cc_by_nd_4_0" | "cc_by_nc_sa_4_0" | "editorial_permission" | "direct_permission" | "all_rights_reserved" | "custom" | "unknown";
export type MediaUsage = "web" | "print" | "social" | "newsletter" | "broadcast" | "archive" | "internal";
export type MediaRightsStatus = "pending" | "cleared" | "restricted" | "disputed" | "rejected" | "expired";

export type PublishedMediaAsset = {
  id: string;
  title: string;
  media_type: MediaType;
  media_url: string;
  alt_text: string | null;
  caption: string | null;
  creator_name: string;
  rights_holder: string;
  license_code: MediaLicenseCode;
  attribution: string | null;
  usage_context: MediaUsage;
};

export type MediaAssetAdmin = {
  id: string;
  title: string;
  media_type: MediaType;
  storage_url: string;
  origin_url: string | null;
  upload_source: "external" | "uploaded";
  storage_key: string | null;
  original_filename: string | null;
  detected_mime_type: string | null;
  sha256_digest: string | null;
  file_size_bytes: number | null;
  scan_status: "not_applicable" | "clean" | "infected" | "failed";
  scan_engine: string | null;
  scanned_at: string | null;
  creator_name: string;
  rights_holder: string;
  license_code: MediaLicenseCode;
  license_url: string | null;
  permitted_uses: MediaUsage[];
  publication_restrictions: string | null;
  required_attribution: string | null;
  evidence_url: string | null;
  rights_status: MediaRightsStatus;
  rights_expires_at: string | null;
  rights_verified_at: string | null;
  rights_review_note: string | null;
  reviewed_by_user_id: string | null;
  is_active: boolean;
  created_at: string;
  attachments: { id: string; article_slug: string; version_number: number; usage_context: MediaUsage; alt_text: string | null; caption: string | null; display_order: number; created_at: string }[];
  history: { id: string; actor_user_id: string | null; event_type: string; from_status: MediaRightsStatus | null; to_status: MediaRightsStatus | null; note: string | null; changed_fields: string[]; created_at: string }[];
};

export type MediaAssetCreateInput = {
  title: string;
  media_type: MediaType;
  storage_url: string;
  origin_url: string | null;
  creator_name: string;
  rights_holder: string;
  license_code: MediaLicenseCode;
  license_url: string | null;
  permitted_uses: MediaUsage[];
  publication_restrictions: string | null;
  required_attribution: string | null;
  evidence_url: string | null;
  article_slug?: string | null;
  version_number?: number | null;
  usage_context?: MediaUsage;
  alt_text?: string | null;
  caption?: string | null;
};

export type MediaRightsReviewInput = {
  decision: "cleared" | "restricted" | "disputed" | "rejected";
  note?: string | null;
  rights_expires_at?: string | null;
};

export async function getMediaAssets(statusFilter?: MediaRightsStatus): Promise<MediaAssetAdmin[]> {
  await refreshAccessToken();
  const params = new URLSearchParams({ limit: "100" });
  if (statusFilter) params.set("status", statusFilter);
  const result = await request<{ items: MediaAssetAdmin[]; total: number }>("/api/media-assets?" + params.toString());
  return result.items;
}

export async function createMediaAsset(payload: MediaAssetCreateInput): Promise<MediaAssetAdmin> {
  await refreshAccessToken();
  return request<MediaAssetAdmin>("/api/media-assets", { method: "POST", body: JSON.stringify(payload) });
}

export async function uploadMediaAsset(payload: FormData): Promise<MediaAssetAdmin> {
  await refreshAccessToken();
  const headers = new Headers();
  if (accessToken) headers.set("Authorization", "Bearer " + accessToken);
  const response = await fetch(API_BASE + "/api/media-assets/upload", {
    method: "POST",
    headers,
    body: payload,
    credentials: "include",
  });
  return parseResponse<MediaAssetAdmin>(response);
}

export function publicMediaUrl(value: string): string {
  if (value.startsWith("https://")) return value;
  return API_BASE.replace(/\/$/, "") + (value.startsWith("/") ? value : "/" + value);
}

export async function reviewMediaAsset(id: string, payload: MediaRightsReviewInput): Promise<MediaAssetAdmin> {
  await refreshAccessToken();
  return request<MediaAssetAdmin>("/api/media-assets/" + encodeURIComponent(id) + "/review", { method: "POST", body: JSON.stringify(payload) });
}

export async function updateMediaAsset(id: string, payload: Partial<MediaAssetCreateInput> & { is_active?: boolean }): Promise<MediaAssetAdmin> {
  await refreshAccessToken();
  return request<MediaAssetAdmin>("/api/media-assets/" + encodeURIComponent(id), { method: "PATCH", body: JSON.stringify(payload) });
}

export async function deactivateMediaAsset(id: string): Promise<MediaAssetAdmin> {
  await refreshAccessToken();
  return request<MediaAssetAdmin>("/api/media-assets/" + encodeURIComponent(id), { method: "DELETE" });
}

export async function attachMediaAsset(id: string, payload: { article_slug: string; version_number: number; usage_context: MediaUsage; alt_text?: string | null; caption?: string | null; display_order?: number }): Promise<MediaAssetAdmin> {
  await refreshAccessToken();
  return request<MediaAssetAdmin>("/api/media-assets/" + encodeURIComponent(id) + "/attachments", { method: "POST", body: JSON.stringify(payload) });
}

export type NewsPublicItem = {
  id: string;
  slug: string;
  title: string;
  subtitle: string | null;
  summary: string;
  body: string;
  category_id: string | null;
  published_at: string;
  reporter: ReporterPublicSummary | null;
  tags?: NewsTag[];
  media_assets: PublishedMediaAsset[];
  version_number: number;
  public_notice_type?: string | null;
  public_notice?: string | null;
  public_notice_at?: string | null;
};

export type NewsPublicTimelineEvent = {
  event_type: "published" | "correction_published" | "unpublished" | "retracted";
  label: string;
  message: string;
  occurred_at: string;
};

export type NewsPublicTimeline = {
  slug: string;
  items: NewsPublicTimelineEvent[];
};

export async function getPublishedNews(limit = 6): Promise<NewsPublicItem[]> {
  const response = await fetch(API_BASE + "/api/news?limit=" + encodeURIComponent(String(limit)), {
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  return parseResponse<NewsPublicItem[]>(response);
}

export async function getPublishedNewsArticle(slug: string): Promise<NewsPublicItem> {
  const response = await fetch(API_BASE + "/api/news/" + encodeURIComponent(slug), {
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  return parseResponse<NewsPublicItem>(response);
}

export type NewsDraftItem = {
  id: string;
  slug: string;
  title: string;
  subtitle: string | null;
  summary: string;
  body: string;
  status: string;
  risk_level: "routine" | "sensitive" | "high";
  risk_assessment_note: string | null;
  current_version_number: number;
  published_version_number: number | null;
  scheduled_publish_at: string | null;
  scheduled_by_user_id: string | null;
  retracted_at: string | null;
  retraction_note: string | null;
  author_user_id: string;
  created_at: string;
  updated_at: string;
};

export type NewsDraftPayload = {
  slug: string;
  title: string;
  subtitle?: string | null;
  summary: string;
  body: string;
  category_id?: string | null;
  edit_note?: string | null;
};

export async function getMyDrafts(): Promise<NewsDraftItem[]> {
  return request<NewsDraftItem[]>("/api/news/drafts/mine");
}

export async function getEditorialQueue(
  queueStatus: "submitted" | "approved" = "submitted",
): Promise<NewsDraftItem[]> {
  return request<NewsDraftItem[]>("/api/news/editorial/queue?status=" + encodeURIComponent(queueStatus));
}

export async function createNewsDraft(payload: NewsDraftPayload): Promise<NewsDraftItem> {
  return request<NewsDraftItem>("/api/news/drafts", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function addNewsSource(
  articleId: string,
  payload: { title: string; url: string; source_type: string; note?: string },
): Promise<{ id: string; article_id: string; title: string; url: string }> {
  return request("/api/news/" + encodeURIComponent(articleId) + "/sources", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function submitNews(articleId: string): Promise<NewsDraftItem> {
  return request<NewsDraftItem>("/api/news/" + encodeURIComponent(articleId) + "/submit", { method: "POST" });
}

export async function decideNews(
  articleId: string,
  decision: "approved" | "revision_required" | "rejected",
  note: string,
): Promise<NewsDraftItem> {
  return request<NewsDraftItem>("/api/news/" + encodeURIComponent(articleId) + "/decision", {
    method: "POST",
    body: JSON.stringify({ decision, note }),
  });
}

export async function publishNews(articleId: string): Promise<NewsDraftItem> {
  return request<NewsDraftItem>("/api/news/" + encodeURIComponent(articleId) + "/publish", { method: "POST" });
}

export type NewsTipSubmitPayload = {
  reporter_name?: string | null;
  contact_email?: string | null;
  title: string;
  description: string;
  category?: string | null;
  event_location?: string | null;
  confidentiality: boolean;
  consent: boolean;
};

export type NewsTipCreated = {
  tracking_code: string;
  status: string;
  created_at: string;
};

export type NewsTipStatus = {
  status: string;
  public_note: string | null;
  created_at: string;
  updated_at: string;
};

export async function submitNewsTip(payload: NewsTipSubmitPayload): Promise<NewsTipCreated> {
  return request<NewsTipCreated>("/api/tips", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getNewsTipStatus(trackingCode: string): Promise<NewsTipStatus> {
  return request<NewsTipStatus>("/api/tips/status/" + encodeURIComponent(trackingCode));
}

export type NewsTipStatusCode =
  | "received"
  | "initial_review"
  | "assigned"
  | "under_investigation"
  | "more_information_required"
  | "accepted"
  | "rejected"
  | "closed";

export type NewsTipQueueItem = {
  id: string;
  title: string | null;
  category: string | null;
  event_location: string | null;
  confidentiality: boolean;
  status: NewsTipStatusCode;
  created_at: string;
};

export type NewsTipPrivateDetail = {
  id: string;
  reporter_name: string | null;
  contact_email: string | null;
  title: string;
  description: string;
  category: string | null;
  event_location: string | null;
  occurred_at: string | null;
  confidentiality: boolean;
  status: NewsTipStatusCode;
  public_note: string | null;
  internal_note: string | null;
  created_at: string;
  updated_at: string;
};

export async function getNewsTipInbox(status?: NewsTipStatusCode): Promise<NewsTipQueueItem[]> {
  const query = status ? "?status=" + encodeURIComponent(status) : "";
  return request<NewsTipQueueItem[]>("/api/tips/inbox" + query);
}

export async function getNewsTipPrivateDetail(tipId: string): Promise<NewsTipPrivateDetail> {
  return request<NewsTipPrivateDetail>("/api/tips/" + encodeURIComponent(tipId) + "/details");
}

export async function updateNewsTipStatus(
  tipId: string,
  status: Exclude<NewsTipStatusCode, "received">,
  publicNote: string,
  internalNote: string,
): Promise<NewsTipStatus> {
  return request<NewsTipStatus>("/api/tips/" + encodeURIComponent(tipId) + "/status", {
    method: "PATCH",
    body: JSON.stringify({
      status,
      public_note: publicNote || null,
      internal_note: internalNote || null,
    }),
  });
}

export type NewsEditorialDetail = {
  article: NewsDraftItem;
  versions: Array<{
    version_number: number;
    title: string;
    subtitle: string | null;
    summary: string;
    body: string;
    edit_note: string | null;
    created_by_user_id: string;
    created_at: string;
  }>;
  sources: Array<{
    id: string;
    version_number: number;
    title: string;
    url: string | null;
    source_type: string;
    note: string | null;
    created_by_user_id: string | null;
    confidentiality_level: "public" | "confidential" | "anonymous";
    lifecycle_status: "active" | "disputed" | "unavailable" | "archived" | "superseded";
    is_redacted: boolean;
    latest_review_decision: "verified" | "disputed" | "needs_more_evidence" | "unavailable" | null;
    created_at: string;
  }>;
  source_reviews: Array<{
    id: string;
    source_id: string;
    version_number: number;
    reviewer_user_id: string | null;
    decision: "verified" | "disputed" | "needs_more_evidence" | "unavailable";
    review_method: "primary_document" | "official_record" | "direct_contact" | "cross_source_corroboration" | "archived_copy" | "other";
    evidence_note: string | null;
    evidence_digest: string | null;
    created_at: string;
  }>;
  fact_checks: Array<{
    id: string;
    version_number: number;
    reviewer_user_id: string;
    decision: string;
    evidence_items: Array<{
      claim: string;
      source_title: string;
      source_url: string;
      finding: string;
      excerpt: string | null;
    }>;
    note: string | null;
    created_at: string;
  }>;
  legal_reviews: Array<{
    id: string;
    version_number: number;
    reviewer_user_id: string;
    decision: string;
    areas_reviewed: string[];
    rationale: string;
    created_at: string;
  }>;
  approvals: Array<{
    id: string;
    version_number: number;
    approver_user_id: string;
    decision: string;
    note: string | null;
    created_at: string;
  }>;
} & { lifecycle_events: NewsLifecycleEventDto[] };


export async function getNewsEditorialDetail(articleId: string): Promise<NewsEditorialDetail> {
  return request<NewsEditorialDetail>(
    "/api/news/" + encodeURIComponent(articleId) + "/editorial-detail",
  );
}

export type AuditEvent = {
  id: string;
  actor_user_id: string | null;
  actor_type: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  outcome: "success" | "failure" | "denied";
  metadata_json: Record<string, unknown>;
  request_id: string | null;
  created_at: string;
};

export async function getAuditEvents(limit = 50): Promise<AuditEvent[]> {
  return request<AuditEvent[]>("/api/audit/events?limit=" + encodeURIComponent(String(limit)));
}


export type AuthAbuseFingerprintMetric = {
  fingerprint_prefix: string;
  event_count: number;
  failed_attempts: number;
  lockout_events: number;
  blocked_attempts: number;
};

export type AuthLockedAccountItem = {
  user_id: string;
  masked_email: string;
  failed_attempts: number;
  locked_until: string;
  last_failed_at: string | null;
};

export type AuthSecurityDashboard = {
  generated_at: string;
  period_start: string;
  period_hours: number;
  failed_logins: number;
  lockout_events: number;
  blocked_attempts: number;
  active_locked_accounts: number;
  locked_accounts: AuthLockedAccountItem[];
  top_account_fingerprints: AuthAbuseFingerprintMetric[];
  top_client_fingerprints: AuthAbuseFingerprintMetric[];
  sampled_event_count: number;
  event_sample_truncated: boolean;
};

export async function getAuthSecurityDashboard(
  periodHours = 24,
): Promise<AuthSecurityDashboard> {
  await refreshAccessToken();
  return request<AuthSecurityDashboard>(
    "/api/audit/auth-security?period_hours=" + encodeURIComponent(String(periodHours)),
  );
}

export type WorkerHeartbeatItem = {
  worker: string;
  status: "starting" | "idle" | "busy" | "error" | "stale" | "unknown" | "unavailable";
  last_seen_at: string | null;
  age_seconds: number | null;
};

export type WorkerHeartbeatResponse = {
  redis_available: boolean;
  checked_at: string;
  workers: WorkerHeartbeatItem[];
};

export type NotificationDigestOperationsResponse = {
  status_counts: Record<
    "pending" | "sending" | "sent" | "failed" | "delivery_unknown" | "cancelled",
    number
  >;
  delivery_unknown: Array<{
    id: string;
    period_key: string;
    notification_count: number;
    attempt_count: number;
    created_at: string;
    last_error_code: string | null;
  }>;
};

export type NotificationDigestManualReviewResolution =
  | "confirmed_sent"
  | "confirmed_not_sent";

export type NotificationDigestManualReviewResult = {
  id: string;
  period_key: string;
  status: "sent" | "failed";
  manual_resolution: NotificationDigestManualReviewResolution;
  reviewed_at: string;
  next_attempt_at: string | null;
  sent_at: string | null;
};

export async function reviewNotificationDigestDelivery(
  deliveryId: string,
  resolution: NotificationDigestManualReviewResolution,
  reason: string,
): Promise<NotificationDigestManualReviewResult> {
  await refreshAccessToken();
  return request<NotificationDigestManualReviewResult>(
    "/api/admin/operations/notification-digests/" +
      encodeURIComponent(deliveryId) +
      "/review",
    {
      method: "PATCH",
      body: JSON.stringify({ resolution, reason }),
    },
  );
}

export async function getWorkerHeartbeats(): Promise<WorkerHeartbeatResponse> {
  await refreshAccessToken();
  return request<WorkerHeartbeatResponse>("/api/admin/operations/workers");
}

export async function getNotificationDigestOperations(): Promise<NotificationDigestOperationsResponse> {
  await refreshAccessToken();
  return request<NotificationDigestOperationsResponse>(
    "/api/admin/operations/notification-digests",
  );
}

export type AuthSession = {
  id: string;
  created_at: string;
  expires_at: string;
  revoked_at: string | null;
  is_current: boolean;
};

export async function getAuthSessions(): Promise<AuthSession[]> {
  return request<AuthSession[]>("/api/auth/sessions");
}

export async function revokeAuthSession(sessionId: string): Promise<void> {
  return request<void>("/api/auth/sessions/" + encodeURIComponent(sessionId), {
    method: "DELETE",
  });
}

export async function revokeAllAuthSessions(): Promise<void> {
  return request<void>("/api/auth/sessions/revoke-all", { method: "POST" });
}

export async function verifyEmail(token: string): Promise<{ message: string }> {
  return request<{ message: string }>("/api/auth/verify-email", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

export async function resendVerification(email: string): Promise<{ message: string }> {
  return request<{ message: string }>("/api/auth/verification/resend", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export async function requestPasswordReset(email: string): Promise<{ message: string }> {
  return request<{ message: string }>("/api/auth/password/forgot", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export async function resetPassword(token: string, newPassword: string): Promise<{ message: string }> {
  return request<{ message: string }>("/api/auth/password/reset", {
    method: "POST",
    body: JSON.stringify({ token, new_password: newPassword }),
  });
}

export type MfaStatus = {
  enabled: boolean;
  remaining_recovery_codes: number;
};

export type MfaSetup = {
  secret: string;
  provisioning_uri: string;
  expires_in: number;
};

export type MfaRecoveryCodes = {
  recovery_codes: string[];
  message: string;
};

export async function getMfaStatus(): Promise<MfaStatus> {
  return request<MfaStatus>("/api/auth/mfa/status");
}

export async function startMfaSetup(password: string): Promise<MfaSetup> {
  return request<MfaSetup>("/api/auth/mfa/setup", {
    method: "POST",
    body: JSON.stringify({ password }),
  });
}

export async function enableMfa(password: string, code: string): Promise<MfaRecoveryCodes> {
  return request<MfaRecoveryCodes>("/api/auth/mfa/enable", {
    method: "POST",
    body: JSON.stringify({ password, code }),
  });
}

export async function disableMfa(password: string, code: string): Promise<{ message: string }> {
  return request<{ message: string }>("/api/auth/mfa/disable", {
    method: "POST",
    body: JSON.stringify({ password, code }),
  });
}

export async function regenerateMfaRecoveryCodes(password: string, code: string): Promise<MfaRecoveryCodes> {
  return request<MfaRecoveryCodes>("/api/auth/mfa/recovery-codes", {
    method: "POST",
    body: JSON.stringify({ password, code }),
  });
}


export type NewsRiskLevel = "routine" | "sensitive" | "high";
export type FactCheckDecision = "verified" | "revision_required" | "disputed";
export type LegalReviewDecision = "cleared" | "revision_required" | "hold";

export type FactCheckEvidenceInput = {
  claim: string;
  source_title: string;
  source_url: string;
  finding: string;
  excerpt?: string | null;
};

export async function getFactCheckQueue(): Promise<NewsDraftItem[]> {
  return request<NewsDraftItem[]>("/api/news/fact-check/queue");
}

export async function getLegalReviewQueue(): Promise<NewsDraftItem[]> {
  return request<NewsDraftItem[]>("/api/news/legal-review/queue");
}

export async function updateNewsRisk(
  articleId: string,
  riskLevel: NewsRiskLevel,
  rationale: string,
): Promise<NewsDraftItem> {
  return request<NewsDraftItem>("/api/news/" + encodeURIComponent(articleId) + "/risk", {
    method: "PATCH",
    body: JSON.stringify({ risk_level: riskLevel, rationale }),
  });
}

export async function submitFactCheck(
  articleId: string,
  decision: FactCheckDecision,
  evidenceItems: FactCheckEvidenceInput[],
  note?: string,
): Promise<NewsEditorialDetail["fact_checks"][number]> {
  return request("/api/news/" + encodeURIComponent(articleId) + "/fact-check", {
    method: "POST",
    body: JSON.stringify({ decision, evidence_items: evidenceItems, note }),
  });
}

export async function submitLegalReview(
  articleId: string,
  decision: LegalReviewDecision,
  areasReviewed: string[],
  rationale: string,
): Promise<NewsEditorialDetail["legal_reviews"][number]> {
  return request("/api/news/" + encodeURIComponent(articleId) + "/legal-review", {
    method: "POST",
    body: JSON.stringify({ decision, areas_reviewed: areasReviewed, rationale }),
  });
}



export type AIProviderDto = {
  id: string;
  slug: string;
  display_name: string;
  provider_type: "openai_compatible" | "anthropic" | "gemini" | "ollama";
  base_url: string;
  has_credential: boolean;
  enabled: boolean;
  created_at: string;
  updated_at: string;
};

export type AIModelDto = {
  id: string;
  provider_id: string;
  provider_slug: string;
  model_key: string;
  display_name: string;
  max_context_tokens: number;
  capabilities: string[];
  supported_tasks: string[];
  billing_tier: "free" | "paid" | "unknown";
  license_name: string | null;
  commercial_use_allowed: boolean | null;
  input_cost_per_million: number | null;
  output_cost_per_million: number | null;
  enabled: boolean;
  created_at: string;
  updated_at: string;
};

export type EmergencyStopDto = {
  emergency_kill_switch: boolean;
  reason: string;
  triggered_at: string;
  queued_cancelled: number;
  running_stop_requested: number;
};

export type EmergencyRecoveryDto = {
  emergency_kill_switch: boolean;
  ai_enabled: boolean;
  autonomy_level: number;
  recovered_at: string;
  message: string;
};

export type AIGatewayPolicyDto = {
  ai_enabled: boolean;
  emergency_kill_switch: boolean;
  emergency_kill_reason: string | null;
  emergency_kill_triggered_at: string | null;
  emergency_kill_triggered_by_user_id: string | null;
  emergency_kill_recovered_at: string | null;
  emergency_kill_recovered_by_user_id: string | null;
  autonomy_level: number;
  allow_paid_models: boolean;
  daily_request_limit: number;
  daily_token_limit: number;
  monthly_budget_usd: number | null;
  max_output_tokens: number;
  default_model_id: string | null;
  fallback_model_id: string | null;
  task_routes: Record<string, string>;
  updated_by_user_id: string | null;
  updated_at: string;
};

export type AIUsageSummaryDto = {
  requests_today: number;
  successful_today: number;
  failed_today: number;
  input_tokens_today: number;
  output_tokens_today: number;
  estimated_cost_today_usd: number;
  requests_this_month: number;
  estimated_cost_this_month_usd: number;
};

export type AIProviderCreatePayload = {
  slug: string;
  display_name: string;
  provider_type: AIProviderDto["provider_type"];
  base_url?: string | null;
  api_key?: string | null;
  enabled: boolean;
};

export type AIModelCreatePayload = {
  provider_id: string;
  model_key: string;
  display_name: string;
  max_context_tokens: number;
  capabilities: string[];
  supported_tasks: string[];
  billing_tier: AIModelDto["billing_tier"];
  license_name?: string | null;
  commercial_use_allowed?: boolean | null;
  input_cost_per_million?: number | null;
  output_cost_per_million?: number | null;
  enabled: boolean;
};

export async function getAIProviders(): Promise<AIProviderDto[]> {
  return request<AIProviderDto[]>("/api/ai/admin/providers");
}

export async function createAIProvider(payload: AIProviderCreatePayload): Promise<AIProviderDto> {
  return request<AIProviderDto>("/api/ai/admin/providers", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateAIProvider(
  providerId: string,
  changes: { display_name?: string; enabled?: boolean; base_url?: string },
): Promise<AIProviderDto> {
  return request<AIProviderDto>("/api/ai/admin/providers/" + encodeURIComponent(providerId), {
    method: "PATCH",
    body: JSON.stringify(changes),
  });
}

export async function rotateAIProviderKey(providerId: string, apiKey: string): Promise<AIProviderDto> {
  return request<AIProviderDto>("/api/ai/admin/providers/" + encodeURIComponent(providerId) + "/credential", {
    method: "POST",
    body: JSON.stringify({ api_key: apiKey }),
  });
}

export async function getAIModels(): Promise<AIModelDto[]> {
  return request<AIModelDto[]>("/api/ai/admin/models");
}

export async function createAIModel(payload: AIModelCreatePayload): Promise<AIModelDto> {
  return request<AIModelDto>("/api/ai/admin/models", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateAIModel(
  modelId: string,
  changes: Partial<Omit<AIModelCreatePayload, "provider_id">>,
): Promise<AIModelDto> {
  return request<AIModelDto>("/api/ai/admin/models/" + encodeURIComponent(modelId), {
    method: "PATCH",
    body: JSON.stringify(changes),
  });
}

export async function getAIGatewayPolicy(): Promise<AIGatewayPolicyDto> {
  return request<AIGatewayPolicyDto>("/api/ai/admin/policy");
}

export async function updateAIGatewayPolicy(
  payload: Omit<AIGatewayPolicyDto, "updated_by_user_id" | "updated_at" | "emergency_kill_switch" | "emergency_kill_reason" | "emergency_kill_triggered_at" | "emergency_kill_triggered_by_user_id" | "emergency_kill_recovered_at" | "emergency_kill_recovered_by_user_id">,
): Promise<AIGatewayPolicyDto> {
  return request<AIGatewayPolicyDto>("/api/ai/admin/policy", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function activateAIEmergencyStop(reason: string): Promise<EmergencyStopDto> {
  await refreshAccessToken();
  return request<EmergencyStopDto>("/api/ai/admin/emergency-stop", {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export async function recoverAIEmergencyStop(reason: string): Promise<EmergencyRecoveryDto> {
  await refreshAccessToken();
  return request<EmergencyRecoveryDto>("/api/ai/admin/emergency-stop/recover", {
    method: "POST",
    body: JSON.stringify({ confirmation: "RESUME_AUTONOMOUS_AI", reason }),
  });
}

export async function getAIUsageSummary(): Promise<AIUsageSummaryDto> {
  return request<AIUsageSummaryDto>("/api/ai/admin/usage");
}

export async function resolveAIModel(taskType: string): Promise<{
  task_type: string;
  provider_slug: string;
  model_id: string;
  model_key: string;
  billing_tier: string;
  max_output_tokens: number;
  fallback_model_id: string | null;
  execution_allowed: boolean;
}> {
  return request("/api/ai/admin/resolve-model?task_type=" + encodeURIComponent(taskType));
}



export type AIAgentDefinitionDto = {
  id: string;
  slug: string;
  display_name: string;
  description: string;
  supported_tasks: string[];
  allowed_roles: string[];
  allowed_tools: string[];
  assigned_model_id: string | null;
  daily_request_limit: number | null;
  daily_token_limit: number | null;
  monthly_budget_usd: number | null;
  enabled: boolean;
  prompt_version: number;
  created_at: string;
  updated_at: string;
};

export type AIAgentTaskDto = {
  id: string;
  correlation_id: string;
  agent_slug: string;
  task_type: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  requires_human_review: boolean;
  attempts: number;
  retry_of_task_id: string | null;
  selected_model_id: string | null;
  input_digest: string;
  output_digest: string | null;
  error_code: string | null;
  stop_requested_at: string | null;
  stop_reason: string | null;
  stop_source: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  input_text: string;
  output_text: string | null;
  review_status: "pending" | "approved" | "revision_requested" | "rejected" | null;
  reviewed_by_user_id: string | null;
  reviewed_at: string | null;
  review_note: string | null;
  runs: Array<{
    id: string;
    attempt_number: number;
    provider_id: string | null;
    model_id: string | null;
    status: string;
    input_tokens: number;
    output_tokens: number;
    latency_ms: number | null;
    error_code: string | null;
    created_at: string;
    completed_at: string | null;
  }>;
};

export type AIAgentTaskCreatePayload = {
  agent_slug: string;
  task_type: "draft" | "copy_edit" | "summarize" | "headline_suggestions" | "claim_extraction" | "seo" | "comment_moderation";
  content: string;
  instruction?: string | null;
};

export async function getAIAgents(): Promise<AIAgentDefinitionDto[]> {
  return request<AIAgentDefinitionDto[]>("/api/ai/agents");
}

export async function createAIAgentTask(payload: AIAgentTaskCreatePayload): Promise<AIAgentTaskDto> {
  return request<AIAgentTaskDto>("/api/ai/tasks", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getAIAgentTasks(): Promise<AIAgentTaskDto[]> {
  return request<AIAgentTaskDto[]>("/api/ai/tasks");
}

export async function executeAIAgentTask(taskId: string): Promise<AIAgentTaskDto> {
  return request<AIAgentTaskDto>("/api/ai/tasks/" + encodeURIComponent(taskId) + "/execute", {
    method: "POST",
  });
}

export async function cancelAIAgentTask(taskId: string): Promise<AIAgentTaskDto> {
  return request<AIAgentTaskDto>("/api/ai/tasks/" + encodeURIComponent(taskId) + "/cancel", {
    method: "POST",
  });
}

export async function retryAIAgentTask(taskId: string): Promise<AIAgentTaskDto> {
  return request<AIAgentTaskDto>("/api/ai/tasks/" + encodeURIComponent(taskId) + "/retry", {
    method: "POST",
  });
}

export async function requestStopAIAgentTask(taskId: string, reason: string): Promise<AIAgentTaskDto> {
  return request<AIAgentTaskDto>("/api/ai/tasks/" + encodeURIComponent(taskId) + "/stop", {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export async function getAIAgentTask(taskId: string): Promise<AIAgentTaskDto> {
  return request<AIAgentTaskDto>("/api/ai/tasks/" + encodeURIComponent(taskId));
}

export type AIAgentTaskReviewPayload = {
  decision: "approved" | "revision_requested" | "rejected";
  note: string;
};

export async function getAIAgentReviewInbox(): Promise<AIAgentTaskDto[]> {
  return request<AIAgentTaskDto[]>("/api/ai/admin/review-inbox");
}

export async function reviewAIAgentTask(
  taskId: string,
  payload: AIAgentTaskReviewPayload,
): Promise<AIAgentTaskDto> {
  return request<AIAgentTaskDto>("/api/ai/admin/tasks/" + encodeURIComponent(taskId) + "/review", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export type AIAgentDefinitionCreatePayload = {
  slug: string;
  display_name: string;
  description: string;
  system_prompt: string;
  supported_tasks: Array<"draft" | "copy_edit" | "summarize" | "headline_suggestions" | "claim_extraction" | "seo">;
  allowed_roles: Array<"reporter" | "section_editor" | "editor_in_chief" | "super_admin" | "fact_checker" | "legal_reviewer">;
  allowed_tools?: string[];
  assigned_model_id?: string | null;
  daily_request_limit?: number | null;
  daily_token_limit?: number | null;
  monthly_budget_usd?: number | null;
  enabled?: boolean;
};

export type AIAgentDefinitionUpdatePayload = Partial<Omit<AIAgentDefinitionCreatePayload, "slug">>;

export async function createAIAgentDefinition(payload: AIAgentDefinitionCreatePayload): Promise<AIAgentDefinitionDto> {
  return request<AIAgentDefinitionDto>("/api/ai/admin/agents", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateAIAgentDefinition(
  slug: string,
  payload: AIAgentDefinitionUpdatePayload,
): Promise<AIAgentDefinitionDto> {
  return request<AIAgentDefinitionDto>("/api/ai/admin/agents/" + encodeURIComponent(slug), {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deactivateAIAgentDefinition(slug: string): Promise<AIAgentDefinitionDto> {
  return request<AIAgentDefinitionDto>("/api/ai/admin/agents/" + encodeURIComponent(slug), {
    method: "DELETE",
  });
}

export async function getAdminAIAgents(): Promise<AIAgentDefinitionDto[]> {
  return request<AIAgentDefinitionDto[]>("/api/ai/admin/agents");
}

export async function setAIAgentEnabled(agentSlug: string, enabled: boolean): Promise<AIAgentDefinitionDto> {
  return request<AIAgentDefinitionDto>("/api/ai/admin/agents/" + encodeURIComponent(agentSlug), {
    method: "PATCH",
    body: JSON.stringify({ enabled }),
  });
}


export type AIAgentWorkflowNodeInput = {
  node_key: string;
  agent_slug: string;
  task_type: "draft" | "copy_edit" | "summarize" | "headline_suggestions" | "claim_extraction" | "seo";
  depends_on: string[];
  requires_approval: boolean;
};

export type AIAgentWorkflowDefinitionDto = {
  id: string;
  slug: string;
  display_name: string;
  description: string;
  nodes: AIAgentWorkflowNodeInput[];
  enabled: boolean;
  created_at: string;
  updated_at: string;
};

export type AIAgentWorkflowRunNodeDto = {
  id: string;
  node_key: string;
  agent_slug: string;
  task_type: string;
  depends_on: string[];
  requires_approval: boolean;
  status: "pending" | "queued" | "awaiting_approval" | "completed" | "revision_requested" | "failed" | "skipped";
  task_id: string | null;
  task_status: string | null;
  review_decision: "approved" | "revision_requested" | "rejected" | null;
  error_code: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
};

export type AIAgentWorkflowRunDto = {
  id: string;
  workflow_slug: string;
  workflow_name: string;
  requested_by_user_id: string;
  status: "queued" | "running" | "awaiting_approval" | "needs_revision" | "completed" | "failed" | "cancelled";
  input_digest: string;
  idempotency_key: string;
  error_code: string | null;
  nodes: AIAgentWorkflowRunNodeDto[];
  created_at: string;
  updated_at: string;
  started_at: string | null;
  completed_at: string | null;
};

export async function getAIAgentWorkflowDefinitions(): Promise<AIAgentWorkflowDefinitionDto[]> {
  return request<AIAgentWorkflowDefinitionDto[]>("/api/ai/admin/workflows");
}

export async function createAIAgentWorkflowDefinition(payload: {
  slug: string;
  display_name: string;
  description: string;
  nodes: AIAgentWorkflowNodeInput[];
  enabled: boolean;
}): Promise<AIAgentWorkflowDefinitionDto> {
  return request<AIAgentWorkflowDefinitionDto>("/api/ai/admin/workflows", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateAIAgentWorkflowDefinition(
  slug: string,
  payload: Partial<Pick<AIAgentWorkflowDefinitionDto, "display_name" | "description" | "nodes" | "enabled">>,
): Promise<AIAgentWorkflowDefinitionDto> {
  return request<AIAgentWorkflowDefinitionDto>("/api/ai/admin/workflows/" + encodeURIComponent(slug), {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deactivateAIAgentWorkflowDefinition(slug: string): Promise<AIAgentWorkflowDefinitionDto> {
  return request<AIAgentWorkflowDefinitionDto>("/api/ai/admin/workflows/" + encodeURIComponent(slug), {
    method: "DELETE",
  });
}

export async function getAIAgentWorkflowRuns(limit = 50): Promise<AIAgentWorkflowRunDto[]> {
  return request<AIAgentWorkflowRunDto[]>("/api/ai/workflows/runs?limit=" + encodeURIComponent(String(limit)));
}

export async function startAIAgentWorkflowRun(
  slug: string,
  content: string,
  idempotencyKey: string,
): Promise<AIAgentWorkflowRunDto> {
  return request<AIAgentWorkflowRunDto>("/api/ai/workflows/" + encodeURIComponent(slug) + "/runs", {
    method: "POST",
    body: JSON.stringify({ content, idempotency_key: idempotencyKey }),
  });
}

export async function cancelAIAgentWorkflowRun(runId: string): Promise<AIAgentWorkflowRunDto> {
  return request<AIAgentWorkflowRunDto>("/api/ai/workflows/runs/" + encodeURIComponent(runId) + "/cancel", {
    method: "POST",
  });
}



export type NewsLifecycleEventDto = {
  id: string;
  version_number: number | null;
  event_type: string;
  actor_user_id: string | null;
  actor_type: string;
  note: string | null;
  scheduled_for: string | null;
  details_json: Record<string, unknown>;
  created_at: string;
};

export type NewsScheduleDto = {
  scheduled_publish_at: string;
  note?: string | null;
};

export type NewsCorrectionDto = {
  title: string;
  subtitle?: string | null;
  summary: string;
  body: string;
  correction_note: string;
};

export async function scheduleNews(
  articleId: string,
  payload: NewsScheduleDto,
): Promise<NewsDraftItem> {
  return request<NewsDraftItem>("/api/news/" + encodeURIComponent(articleId) + "/schedule", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function cancelNewsSchedule(articleId: string): Promise<NewsDraftItem> {
  return request<NewsDraftItem>("/api/news/" + encodeURIComponent(articleId) + "/schedule/cancel", {
    method: "POST",
  });
}

export async function unpublishNews(articleId: string, reason: string): Promise<NewsDraftItem> {
  return request<NewsDraftItem>("/api/news/" + encodeURIComponent(articleId) + "/unpublish", {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export async function startNewsCorrection(
  articleId: string,
  payload: NewsCorrectionDto,
): Promise<NewsDraftItem> {
  return request<NewsDraftItem>("/api/news/" + encodeURIComponent(articleId) + "/correction", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function retractNews(articleId: string, reason: string): Promise<NewsDraftItem> {
  return request<NewsDraftItem>("/api/news/" + encodeURIComponent(articleId) + "/retract", {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}


export async function getLifecycleNews(articleStatus?: string): Promise<NewsDraftItem[]> {
  const suffix = articleStatus ? "?status=" + encodeURIComponent(articleStatus) : "";
  return request<NewsDraftItem[]>("/api/news/editorial/lifecycle" + suffix);
}



export type RBACPermissionDto = {
  slug: string;
  resource: string;
  action: string;
  description: string;
};

export type RBACRoleDto = {
  id: string;
  slug: string;
  display_name: string;
  description: string;
  is_system: boolean;
  permissions: string[];
};

export type RBACUserSearchResult = {
  id: string;
  email: string;
  primary_role: string;
  is_active: boolean;
};

export type RBACRoleAssignmentDto = {
  id: string;
  role_slug: string;
  display_name: string;
  is_active: boolean;
  granted_by_user_id: string | null;
  created_at: string;
  expires_at: string | null;
  revoked_at: string | null;
};

export type RBACRoleUpdatePayload = {
  roles: string[];
  primary_role: string;
  expires_at?: string | null;
};

export type RBACRoleUpdateResult = {
  user_id: string;
  primary_role: string;
  roles: string[];
  message: string;
};

export async function getRBACRoleCatalog(): Promise<RBACRoleDto[]> {
  return request<RBACRoleDto[]>("/api/admin/rbac/roles");
}

export async function searchRBACUsers(query: string): Promise<RBACUserSearchResult[]> {
  return request<RBACUserSearchResult[]>("/api/admin/rbac/users?query=" + encodeURIComponent(query));
}

export async function getUserRBACAssignments(userId: string): Promise<RBACRoleAssignmentDto[]> {
  return request<RBACRoleAssignmentDto[]>("/api/admin/rbac/users/" + encodeURIComponent(userId) + "/roles");
}

export async function updateUserRBACRoles(
  userId: string,
  payload: RBACRoleUpdatePayload,
): Promise<RBACRoleUpdateResult> {
  return request<RBACRoleUpdateResult>("/api/admin/rbac/users/" + encodeURIComponent(userId) + "/roles", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}



export type OperationsWorkerDto = {
  worker: "ai-worker" | "news-publisher";
  status: "starting" | "idle" | "busy" | "error" | "stale" | "unknown" | "unavailable";
  last_seen_at: string | null;
  age_seconds: number | null;
};

export type OperationsWorkerHealthDto = {
  redis_available: boolean;
  checked_at: string;
  workers: OperationsWorkerDto[];
};

export async function getOperationsWorkerHealth(): Promise<OperationsWorkerHealthDto> {
  return request<OperationsWorkerHealthDto>("/api/admin/operations/workers");
}



export type NewsCategoryItem = {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  parent_id?: string | null;
  image_url?: string | null;
  seo_title?: string | null;
  seo_description?: string | null;
  display_order: number;
};

export type NewsArchiveBucket = {
  year: number;
  month: number;
  article_count: number;
};

export type NewsTag = {
  id: string;
  name: string;
  slug: string;
};

export type NewsSearchQuery = {
  q?: string;
  category?: string;
  author_id?: string;
  author_slug?: string;
  tag?: string;
  content_type?: string;
  from_date?: string;
  to_date?: string;
  year?: number;
  month?: number;
  sort_by?: "date" | "title" | "relevance";
  sort_order?: "asc" | "desc";
  page?: number;
  page_size?: number;
};

export type NewsSearchSuggestion = {
  title: string;
  slug: string;
  category_id: string | null;
  published_at: string;
};

export type NewsSearchResult = {
  items: NewsSearchItem[];
  total: number;
  page: number;
  page_size: number;
  page_count: number;
  suggestions: string[];
};

export async function getPublicNewsCategories(): Promise<NewsCategoryItem[]> {
  return request<NewsCategoryItem[]>("/api/news/categories");
}

export async function getPublicNewsTags(): Promise<NewsTag[]> {
  return request<NewsTag[]>("/api/news/tags");
}

export async function getPublicReporterDirectory(): Promise<ReporterPublicListItem[]> {
  return request<ReporterPublicListItem[]>("/api/reporters");
}

export async function getPublicNewsArchive(year?: number): Promise<NewsArchiveBucket[]> {
  const suffix = year === undefined ? "" : "?year=" + encodeURIComponent(String(year));
  return request<NewsArchiveBucket[]>("/api/news/archive" + suffix);
}

export async function searchPublishedNews(query: NewsSearchQuery = {}): Promise<NewsSearchResult> {
  const params = new URLSearchParams();
  if (query.q?.trim()) params.set("q", query.q.trim());
  if (query.category) params.set("category", query.category);
  if (query.author_id) params.set("author_id", query.author_id.trim());
  if (query.author_slug) params.set("author_slug", query.author_slug);
  if (query.tag) params.set("tag", query.tag);
  if (query.content_type) params.set("content_type", query.content_type);
  if (query.from_date) params.set("from_date", query.from_date);
  if (query.to_date) params.set("to_date", query.to_date);
  if (query.year !== undefined) params.set("year", String(query.year));
  if (query.month !== undefined) params.set("month", String(query.month));
  if (query.sort_by) params.set("sort_by", query.sort_by);
  if (query.sort_order) params.set("sort_order", query.sort_order);
  params.set("page", String(query.page ?? 1));
  params.set("page_size", String(query.page_size ?? 20));
  return request<NewsSearchResult>("/api/news/search?" + params.toString());
}

export async function getPublicNewsSearchSuggestions(query: string): Promise<NewsSearchSuggestion[]> {
  return request<NewsSearchSuggestion[]>(
    "/api/news/search/suggestions?q=" + encodeURIComponent(query.trim()),
  );
}

export type NewsAdminSearchItem = {
  id: string;
  slug: string;
  title: string;
  status: string;
  category_id: string | null;
  author_user_id: string;
  content_type: string;
  tags: NewsTag[];
  current_version_number: number;
  published_version_number: number | null;
  updated_at: string;
};

export type NewsAdminSearchResult = {
  items: NewsAdminSearchItem[];
  total: number;
  page: number;
  page_size: number;
  page_count: number;
};

export type NewsroomSearchQuery = {
  q?: string;
  status_filter?: string;
  category?: string;
  author_id?: string;
  content_type?: string;
  tag?: string;
  from_date?: string;
  to_date?: string;
  page?: number;
  page_size?: number;
};

export async function searchNewsroomRecords(query: NewsroomSearchQuery = {}): Promise<NewsAdminSearchResult> {
  const params = new URLSearchParams();
  for (const key of ["q", "status_filter", "category", "author_id", "content_type", "tag", "from_date", "to_date"] as const) {
    const value = query[key];
    if (value) params.set(key, value);
  }
  params.set("page", String(query.page ?? 1));
  params.set("page_size", String(query.page_size ?? 20));
  return request<NewsAdminSearchResult>("/api/news/search/manage?" + params.toString());
}


export type NewsSearchItem = {
  id: string;
  slug: string;
  title: string;
  subtitle: string | null;
  summary: string;
  category_id: string | null;
  content_type: string;
  tags: NewsTag[];
  published_at: string;
  version_number: number;
};



export type SavedNewsItem = {
  id: string;
  slug: string;
  title: string;
  subtitle: string | null;
  summary: string;
  category_id: string | null;
  published_at: string;
  version_number: number;
  saved_at: string;
};

export type SavedNewsStatus = {
  saved: boolean;
  saved_at: string | null;
  message: string;
};

export async function getSavedNews(): Promise<SavedNewsItem[]> {
  return request<SavedNewsItem[]>("/api/account/saved-news");
}

export async function getSavedNewsStatus(slug: string): Promise<SavedNewsStatus> {
  return request<SavedNewsStatus>(
    "/api/account/saved-news/" + encodeURIComponent(slug) + "/status",
  );
}

export async function saveNews(slug: string): Promise<SavedNewsStatus> {
  return request<SavedNewsStatus>(
    "/api/account/saved-news/" + encodeURIComponent(slug),
    { method: "POST" },
  );
}

export async function unsaveNews(slug: string): Promise<SavedNewsStatus> {
  return request<SavedNewsStatus>(
    "/api/account/saved-news/" + encodeURIComponent(slug),
    { method: "DELETE" },
  );
}



export type EditorialAssignmentStatus =
  | "assigned"
  | "accepted"
  | "in_progress"
  | "blocked"
  | "completed"
  | "cancelled";

export type EditorialAssignmentType =
  | "reporting"
  | "editing"
  | "copy_edit"
  | "fact_check"
  | "legal_review"
  | "publication";

export type EditorialAssignment = {
  id: string;
  article_id: string;
  article_slug: string;
  article_title: string;
  assigned_to_user_id: string;
  assigned_to_email: string;
  assigned_by_user_id: string;
  assigned_by_email: string;
  assignment_type: EditorialAssignmentType;
  status: EditorialAssignmentStatus;
  priority: "low" | "normal" | "high" | "urgent";
  due_at: string | null;
  note: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
};

export type EditorialAssignmentArticleOption = {
  id: string;
  slug: string;
  title: string;
  status: string;
  current_version_number: number;
  published_version_number: number | null;
};

export type EditorialAssignmentStaffCandidate = {
  id: string;
  email: string;
  roles: string[];
};

export type EditorialAssignmentEvent = {
  id: string;
  assignment_id: string;
  actor_user_id: string | null;
  event_type: string;
  from_status: string | null;
  to_status: string | null;
  note: string | null;
  details_json: Record<string, unknown>;
  created_at: string;
};

export async function getMyEditorialAssignments(
  status?: EditorialAssignmentStatus,
): Promise<EditorialAssignment[]> {
  const suffix = status ? "?status=" + encodeURIComponent(status) : "";
  return request<EditorialAssignment[]>("/api/assignments/mine" + suffix);
}

export async function searchAssignmentArticles(query: string): Promise<EditorialAssignmentArticleOption[]> {
  return request<EditorialAssignmentArticleOption[]>(
    "/api/assignments/articles?query=" + encodeURIComponent(query),
  );
}

export async function searchAssignmentStaff(
  assignmentType: EditorialAssignmentType,
  query: string,
): Promise<EditorialAssignmentStaffCandidate[]> {
  return request<EditorialAssignmentStaffCandidate[]>(
    "/api/assignments/staff?assignment_type=" +
      encodeURIComponent(assignmentType) +
      "&query=" +
      encodeURIComponent(query),
  );
}

export async function createEditorialAssignment(
  articleId: string,
  payload: {
    assigned_to_user_id: string;
    assignment_type: EditorialAssignmentType;
    priority: "low" | "normal" | "high" | "urgent";
    due_at?: string | null;
    note?: string | null;
  },
): Promise<EditorialAssignment> {
  return request<EditorialAssignment>("/api/news/" + encodeURIComponent(articleId) + "/assignments", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateEditorialAssignment(
  assignmentId: string,
  status: Exclude<EditorialAssignmentStatus, "assigned">,
  note?: string,
): Promise<EditorialAssignment> {
  return request<EditorialAssignment>("/api/assignments/" + encodeURIComponent(assignmentId), {
    method: "PATCH",
    body: JSON.stringify({ status, note: note || null }),
  });
}

export async function getEditorialAssignmentEvents(
  assignmentId: string,
): Promise<EditorialAssignmentEvent[]> {
  return request<EditorialAssignmentEvent[]>(
    "/api/assignments/" + encodeURIComponent(assignmentId) + "/events",
  );
}



export async function getAssignmentCapabilities(): Promise<{ can_assign: boolean }> {
  return request<{ can_assign: boolean }>("/api/assignments/capabilities");
}



export type NotificationPreferences = {
  assignment_notifications: boolean;
  feedback_notifications: boolean;
  message_notifications: boolean;
  breaking_news_notifications: boolean;
  comment_notifications: boolean;
  daily_digest_notifications: boolean;
  updated_at: string;
};

export async function getNotificationPreferences(): Promise<NotificationPreferences> {
  await refreshAccessToken();
  return request<NotificationPreferences>("/api/notifications/preferences");
}

export async function saveNotificationPreferences(
  payload: Partial<Omit<NotificationPreferences, "updated_at">>,
): Promise<NotificationPreferences> {
  await refreshAccessToken();
  return request<NotificationPreferences>("/api/notifications/preferences", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export type StaffDirectoryCandidate = {
  id: string;
  email: string;
  role: string;
};

export type StaffMessageThread = {
  id: string;
  thread_type: "direct" | "story";
  title: string;
  article_slug: string | null;
  member_count: number;
  unread_count: number;
  last_message_preview: string | null;
  last_message_at: string | null;
  created_at: string;
  updated_at: string;
};

export type StaffMessageItem = {
  id: string;
  sender_user_id: string;
  sender_email: string;
  body: string;
  created_at: string;
};

export async function getStaffDirectory(): Promise<StaffDirectoryCandidate[]> {
  await refreshAccessToken();
  return request<StaffDirectoryCandidate[]>("/api/staff-messages/staff");
}

export async function getStaffMessageThreads(): Promise<StaffMessageThread[]> {
  await refreshAccessToken();
  return request<StaffMessageThread[]>("/api/staff-messages/threads");
}

export async function getStaffMessageThreadMembers(
  threadId: string,
): Promise<StaffDirectoryCandidate[]> {
  await refreshAccessToken();
  return request<StaffDirectoryCandidate[]>(
    "/api/staff-messages/threads/" + encodeURIComponent(threadId) + "/members",
  );
}

export async function getStaffMessages(threadId: string): Promise<StaffMessageItem[]> {
  await refreshAccessToken();
  const result = await request<{ thread_id: string; items: StaffMessageItem[]; limit: number; offset: number }>(
    "/api/staff-messages/threads/" + encodeURIComponent(threadId) + "/messages",
  );
  return result.items;
}

export async function createStaffMessageThread(payload: {
  member_user_ids: string[];
  article_slug?: string | null;
  title?: string | null;
}): Promise<StaffMessageThread> {
  await refreshAccessToken();
  return request<StaffMessageThread>("/api/staff-messages/threads", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function sendStaffMessage(threadId: string, body: string): Promise<StaffMessageItem> {
  await refreshAccessToken();
  return request<StaffMessageItem>(
    "/api/staff-messages/threads/" + encodeURIComponent(threadId) + "/messages",
    { method: "POST", body: JSON.stringify({ body }) },
  );
}

export type NewsletterCampaign = {
  id: string;
  name: string;
  subject: string;
  introduction: string;
  campaign_type: "daily_digest" | "selected_stories" | "custom";
  cadence: "once" | "daily";
  article_slugs: string[];
  status: "draft" | "scheduled" | "sending" | "sent" | "failed" | "needs_review" | "cancelled";
  scheduled_at: string | null;
  next_run_at: string | null;
  last_sent_at: string | null;
  recipient_count: number;
  sent_count: number;
  failed_count: number;
  delivery_unknown_count: number;
  created_at: string;
};

export type NewsletterCampaignCreate = {
  name: string;
  subject: string;
  introduction: string;
  campaign_type: NewsletterCampaign["campaign_type"];
  cadence: NewsletterCampaign["cadence"];
  article_slugs: string[];
};

export async function getNewsletterCampaigns(): Promise<NewsletterCampaign[]> {
  await refreshAccessToken();
  return request<NewsletterCampaign[]>("/api/newsletter/campaigns");
}

export async function createNewsletterCampaign(payload: NewsletterCampaignCreate): Promise<NewsletterCampaign> {
  await refreshAccessToken();
  return request<NewsletterCampaign>("/api/newsletter/campaigns", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function scheduleNewsletterCampaign(id: string, scheduledAt: string): Promise<NewsletterCampaign> {
  await refreshAccessToken();
  return request<NewsletterCampaign>(
    "/api/newsletter/campaigns/" + encodeURIComponent(id) + "/schedule",
    { method: "POST", body: JSON.stringify({ scheduled_at: scheduledAt }) },
  );
}

export async function cancelNewsletterCampaign(id: string): Promise<NewsletterCampaign> {
  await refreshAccessToken();
  return request<NewsletterCampaign>(
    "/api/newsletter/campaigns/" + encodeURIComponent(id) + "/cancel",
    { method: "POST" },
  );
}

export type NewsletterCampaignDelivery = {
  id: string;
  subscription_id: string;
  period_key: string;
  status: "pending" | "sending" | "sent" | "failed" | "delivery_unknown";
  attempt_count: number;
  next_attempt_at: string | null;
  lease_until: string | null;
  sent_at: string | null;
  last_error_code: string | null;
  updated_at: string;
};

export async function getNewsletterCampaignDeliveries(
  campaignId: string,
  limit = 100,
  offset = 0,
): Promise<NewsletterCampaignDelivery[]> {
  await refreshAccessToken();
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return request<NewsletterCampaignDelivery[]>(
    "/api/newsletter/campaigns/" + encodeURIComponent(campaignId) + "/deliveries?" + params.toString(),
  );
}

export async function resolveNewsletterCampaignDelivery(
  campaignId: string,
  deliveryId: string,
  decision: "mark_sent" | "confirm_not_sent_retry",
  reason: string,
): Promise<NewsletterCampaignDelivery> {
  await refreshAccessToken();
  return request<NewsletterCampaignDelivery>(
    "/api/newsletter/campaigns/" + encodeURIComponent(campaignId) +
      "/deliveries/" + encodeURIComponent(deliveryId) + "/resolve",
    {
      method: "POST",
      body: JSON.stringify({ decision, reason }),
    },
  );
}

export type UserNotification = {
  id: string;
  actor_user_id: string | null;
  actor_email: string | null;
  notification_type: "assignment_created" | "assignment_status_changed" | "assignment_cancelled" | "feedback_assigned" | "staff_message_received" | "staff_message_mention" | "breaking_news_created" | "breaking_news_updated" | "comment_moderation_update";
  title: string;
  message: string;
  resource_type: string;
  resource_id: string;
  action_url: string;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
};

export type UserNotificationList = {
  items: UserNotification[];
  unread_count: number;
  limit: number;
  offset: number;
};

export async function getMyNotifications(
  unreadOnly = false,
  limit = 50,
  offset = 0,
): Promise<UserNotificationList> {
  const params = new URLSearchParams({
    unread_only: String(unreadOnly),
    limit: String(limit),
    offset: String(offset),
  });
  return request<UserNotificationList>("/api/notifications?" + params.toString());
}

export async function markNotificationRead(notificationId: string): Promise<{ updated_count: number; message: string }> {
  return request<{ updated_count: number; message: string }>(
    "/api/notifications/" + encodeURIComponent(notificationId) + "/read",
    { method: "PATCH" },
  );
}

export async function markAllNotificationsRead(): Promise<{ updated_count: number; message: string }> {
  return request<{ updated_count: number; message: string }>("/api/notifications/read-all", {
    method: "POST",
  });
}



export type NewsletterMessage = {
  message: string;
};

export async function subscribeNewsletter(
  email: string,
  consent: boolean,
): Promise<NewsletterMessage> {
  return request<NewsletterMessage>("/api/newsletter/subscribe", {
    method: "POST",
    body: JSON.stringify({ email, consent }),
  });
}

export async function confirmNewsletter(token: string): Promise<NewsletterMessage> {
  return request<NewsletterMessage>("/api/newsletter/confirm", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

export async function unsubscribeNewsletter(token: string): Promise<NewsletterMessage> {
  return request<NewsletterMessage>("/api/newsletter/unsubscribe", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}


export type NewsSourceReviewPayload = {
  decision: "verified" | "disputed" | "needs_more_evidence" | "unavailable";
  review_method: "primary_document" | "official_record" | "direct_contact" | "cross_source_corroboration" | "archived_copy" | "other";
  evidence_note: string;
  evidence_digest?: string | null;
};

export async function reviewNewsSource(
  articleId: string,
  sourceId: string,
  payload: NewsSourceReviewPayload,
): Promise<NewsEditorialDetail["source_reviews"][number]> {
  return request<NewsEditorialDetail["source_reviews"][number]>(
    "/api/news/" + encodeURIComponent(articleId) + "/sources/" + encodeURIComponent(sourceId) + "/review",
    { method: "POST", body: JSON.stringify(payload) },
  );
}

export async function updateNewsSourceLifecycle(
  articleId: string,
  sourceId: string,
  lifecycleStatus: "active" | "disputed" | "unavailable" | "archived" | "superseded",
  reason: string,
): Promise<NewsEditorialDetail["sources"][number]> {
  return request<NewsEditorialDetail["sources"][number]>(
    "/api/news/" + encodeURIComponent(articleId) + "/sources/" + encodeURIComponent(sourceId) + "/lifecycle",
    { method: "PATCH", body: JSON.stringify({ lifecycle_status: lifecycleStatus, reason }) },
  );
}


export type ManagedNewsCategory = {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  parent_id: string | null;
  image_url: string | null;
  responsible_user_id: string | null;
  seo_title: string | null;
  seo_description: string | null;
  display_order: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};

export type NewsCategoryPayload = {
  name: string;
  slug: string;
  description: string | null;
  parent_id: string | null;
  image_url: string | null;
  responsible_user_id: string | null;
  seo_title: string | null;
  seo_description: string | null;
  display_order: number;
};

export async function getManagedNewsCategories(): Promise<ManagedNewsCategory[]> {
  return request<ManagedNewsCategory[]>("/api/news/categories/manage");
}

export async function createNewsCategory(payload: NewsCategoryPayload): Promise<ManagedNewsCategory> {
  return request<ManagedNewsCategory>("/api/news/categories", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateNewsCategory(
  id: string,
  payload: NewsCategoryPayload,
): Promise<ManagedNewsCategory> {
  return request<ManagedNewsCategory>("/api/news/categories/" + encodeURIComponent(id), {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deactivateNewsCategory(id: string): Promise<ManagedNewsCategory> {
  return request<ManagedNewsCategory>("/api/news/categories/" + encodeURIComponent(id), {
    method: "DELETE",
  });
}

export async function setNewsCategoryActive(
  id: string,
  isActive: boolean,
): Promise<ManagedNewsCategory> {
  return request<ManagedNewsCategory>("/api/news/categories/" + encodeURIComponent(id), {
    method: "PATCH",
    body: JSON.stringify({ is_active: isActive }),
  });
}


export type NewsCategoryStaffCandidate = {
  id: string;
  email: string;
  roles: string[];
};

export async function searchNewsCategoryStaff(query: string): Promise<NewsCategoryStaffCandidate[]> {
  return request<NewsCategoryStaffCandidate[]>(
    "/api/news/categories/staff?query=" + encodeURIComponent(query),
  );
}


export type HomepageTheme = "editorial" | "classic" | "minimal" | "magazine";
export type HomepageSectionType = "lead" | "breaking" | "featured" | "latest" | "category" | "custom";
export type HomepageSectionTheme = "editorial" | "compact" | "image-led";
export type BreakingPriority = "normal" | "important" | "urgent" | "critical";

export type HomepageStory = {
  id: string;
  slug: string;
  title: string;
  subtitle: string | null;
  summary: string;
  category_id: string | null;
  published_at: string;
  version_number: number;
};

export type HomepageSection = {
  id: string;
  section_key: string;
  title: string;
  section_type: HomepageSectionType;
  category_id: string | null;
  selected_article_ids: string[];
  selected_stories: HomepageStory[];
  display_order: number;
  story_limit: number;
  is_visible: boolean;
  starts_at: string | null;
  ends_at: string | null;
  theme: HomepageSectionTheme;
  breaking_priority: BreakingPriority;
  created_at: string;
  updated_at: string;
};

export type HomepageSectionInput = {
  id?: string;
  section_key: string;
  title: string;
  section_type: HomepageSectionType;
  category_id?: string | null;
  selected_article_ids: string[];
  display_order: number;
  story_limit: number;
  is_visible: boolean;
  starts_at: string | null;
  ends_at: string | null;
  theme: HomepageSectionTheme;
  breaking_priority: BreakingPriority;
};

export type HomepageLayout = {
  theme: HomepageTheme;
  sections: HomepageSection[];
};

export type HomepageLayoutInput = {
  theme: HomepageTheme;
  sections: HomepageSectionInput[];
};

export type HomepagePublicSection = Omit<HomepageSection, "selected_stories"> & {
  stories: HomepageStory[];
};

export type HomepagePublicData = {
  theme: HomepageTheme;
  sections: HomepagePublicSection[];
};

export async function getHomepageLayout(): Promise<HomepageLayout> {
  return request<HomepageLayout>("/api/homepage/layout");
}

export async function saveHomepageLayout(payload: HomepageLayoutInput): Promise<HomepageLayout> {
  return request<HomepageLayout>("/api/homepage/layout", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}






export type ReaderFeedbackType = "correction" | "complaint";
export type ReaderFeedbackStatus = "received" | "triaged" | "in_review" | "resolved" | "rejected";

export type ReaderFeedbackCreateInput = {
  feedback_type: ReaderFeedbackType;
  article_slug: string | null;
  title: string;
  message: string;
  contact_email: string | null;
  contact_consent: boolean;
};

export type ReaderFeedbackCreated = {
  tracking_code: string;
  status: ReaderFeedbackStatus;
  received_at: string;
  message: string;
};

export type ReaderFeedbackPublic = {
  feedback_type: ReaderFeedbackType;
  article_slug: string | null;
  status: ReaderFeedbackStatus;
  received_at: string;
  updated_at: string;
  public_resolution: string | null;
  history: { status: ReaderFeedbackStatus; message: string; created_at: string }[];
};

export type ReaderFeedbackAdminEvent = {
  id: string;
  actor_user_id: string | null;
  event_type: string;
  from_status: ReaderFeedbackStatus | null;
  to_status: ReaderFeedbackStatus | null;
  public_message: string | null;
  internal_note: string | null;
  created_at: string;
};

export type ReaderFeedbackAdminItem = {
  id: string;
  feedback_type: ReaderFeedbackType;
  article_id: string | null;
  article_slug: string | null;
  title: string;
  message: string;
  contact_email: string | null;
  status: ReaderFeedbackStatus;
  assigned_to_user_id: string | null;
  assigned_to_email: string | null;
  public_resolution: string | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
  history: ReaderFeedbackAdminEvent[];
};

export type ReaderFeedbackStaffCandidate = { id: string; email: string };
export type ReaderFeedbackList = {
  items: ReaderFeedbackAdminItem[];
  total: number;
  limit: number;
  offset: number;
};
export type ReaderFeedbackUpdateInput = {
  status?: ReaderFeedbackStatus;
  assigned_to_user_id?: string | null;
  public_message?: string | null;
  internal_note?: string | null;
  public_resolution?: string | null;
};

export async function submitReaderFeedback(payload: ReaderFeedbackCreateInput): Promise<ReaderFeedbackCreated> {
  return request<ReaderFeedbackCreated>("/api/reader-feedback", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function trackReaderFeedback(trackingCode: string): Promise<ReaderFeedbackPublic> {
  return request<ReaderFeedbackPublic>("/api/reader-feedback/track", {
    method: "POST",
    body: JSON.stringify({ tracking_code: trackingCode }),
  });
}

export async function getReaderFeedback(
  status?: ReaderFeedbackStatus,
  feedbackType?: ReaderFeedbackType,
  limit = 50,
): Promise<ReaderFeedbackList> {
  const params = new URLSearchParams({ limit: String(limit) });
  if (status) params.set("status", status);
  if (feedbackType) params.set("feedback_type", feedbackType);
  return request<ReaderFeedbackList>("/api/reader-feedback?" + params.toString());
}

export async function getReaderFeedbackStaff(query = ""): Promise<ReaderFeedbackStaffCandidate[]> {
  return request<ReaderFeedbackStaffCandidate[]>(
    "/api/reader-feedback/staff?query=" + encodeURIComponent(query),
  );
}

export async function updateReaderFeedback(
  id: string,
  payload: ReaderFeedbackUpdateInput,
): Promise<ReaderFeedbackAdminItem> {
  return request<ReaderFeedbackAdminItem>("/api/reader-feedback/" + encodeURIComponent(id), {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export type ReporterPublicSummary = {
  slug: string;
  display_name: string;
  job_title: string | null;
  expertise: string[];
  image_url: string | null;
};

export type ReporterPublicListItem = ReporterPublicSummary & {
  article_count: number;
};

export type ReporterPublicArticle = {
  slug: string;
  title: string;
  summary: string;
  published_at: string;
};

export type ReporterPublicProfile = ReporterPublicSummary & {
  biography: string | null;
  article_count: number;
  latest_articles: ReporterPublicArticle[];
};

export type ReporterProfileInput = {
  slug: string;
  display_name: string;
  job_title: string | null;
  expertise: string[];
  biography: string | null;
  image_url: string | null;
};

export type ReporterProfileSelf = ReporterProfileInput & {
  is_public: boolean;
  created_at: string;
  updated_at: string;
};

export type ReporterProfileAdmin = ReporterProfileSelf & {
  user_id: string;
  email: string;
};

export type ReporterProfileManagerInput = ReporterProfileInput & {
  is_public: boolean;
};

export async function getMyReporterProfile(): Promise<ReporterProfileSelf> {
  return request<ReporterProfileSelf>("/api/reporters/me");
}

export async function saveMyReporterProfile(payload: ReporterProfileInput): Promise<ReporterProfileSelf> {
  return request<ReporterProfileSelf>("/api/reporters/me", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function getReporterProfilesForAdmin(): Promise<ReporterProfileAdmin[]> {
  return request<ReporterProfileAdmin[]>("/api/reporters/manage");
}

export async function saveReporterProfileForAdmin(
  userId: string,
  payload: ReporterProfileManagerInput,
): Promise<ReporterProfileAdmin> {
  return request<ReporterProfileAdmin>("/api/reporters/manage/" + encodeURIComponent(userId), {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}


export type BreakingNewsPriority = "normal" | "important" | "urgent" | "critical";

export type BreakingNewsPublicItem = {
  id: string;
  slug: string;
  title: string;
  summary: string;
  priority: BreakingNewsPriority;
  starts_at: string;
  ends_at: string | null;
  published_at: string;
};

export type BreakingNewsAdminItem = {
  id: string;
  article_id: string;
  article_slug: string;
  article_title: string;
  priority: BreakingNewsPriority;
  is_active: boolean;
  starts_at: string;
  ends_at: string | null;
  internal_note: string | null;
  created_at: string;
  updated_at: string;
};

export type BreakingNewsEventDto = {
  id: string;
  breaking_news_item_id: string | null;
  article_id: string | null;
  actor_user_id: string | null;
  actor_email: string | null;
  event_type: "created" | "updated" | "deactivated";
  before_state: Record<string, unknown> | null;
  after_state: Record<string, unknown> | null;
  reason: string | null;
  created_at: string;
};

export type BreakingNewsCreateInput = {
  article_id: string;
  priority: BreakingNewsPriority;
  starts_at: string | null;
  ends_at: string | null;
  internal_note: string | null;
};

export async function getBreakingNewsForAdmin(): Promise<BreakingNewsAdminItem[]> {
  return request<BreakingNewsAdminItem[]>("/api/breaking-news/manage");
}

export async function getBreakingNewsHistory(itemId: string): Promise<BreakingNewsEventDto[]> {
  return request<BreakingNewsEventDto[]>("/api/breaking-news/" + encodeURIComponent(itemId) + "/history");
}

export async function createBreakingNews(payload: BreakingNewsCreateInput): Promise<BreakingNewsAdminItem> {
  return request<BreakingNewsAdminItem>("/api/breaking-news", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateBreakingNews(
  id: string,
  payload: Partial<Pick<BreakingNewsAdminItem, "priority" | "starts_at" | "ends_at" | "is_active" | "internal_note">>,
): Promise<BreakingNewsAdminItem> {
  return request<BreakingNewsAdminItem>("/api/breaking-news/" + encodeURIComponent(id), {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deactivateBreakingNews(id: string): Promise<BreakingNewsAdminItem> {
  return request<BreakingNewsAdminItem>("/api/breaking-news/" + encodeURIComponent(id), {
    method: "DELETE",
  });
}


export type ReporterPerformanceMetric = {
  user_id: string;
  display_name: string;
  articles_created: number;
  articles_published: number;
  corrected_published_articles: number;
  versions_created: number;
  average_hours_to_publish: number | null;
  assignments_created: number;
  assignments_completed_in_window: number;
  assignments_overdue: number;
};

export type NewsSectionPerformanceMetric = {
  category_id: string | null;
  category_name: string;
  articles_created: number;
  articles_published: number;
  corrected_published_articles: number;
  versions_created: number;
  average_hours_to_publish: number | null;
};

export type EditorialPerformanceKPI = {
  articles_created: number;
  articles_published: number;
  published_articles_retracted: number;
  corrected_published_articles: number;
  correction_rate: number | null;
  versions_created: number;
  average_versions_per_article: number | null;
  average_hours_to_publish: number | null;
  scheduled_articles_published: number;
  scheduled_publish_late: number;
  scheduled_on_time_rate: number | null;
  average_schedule_delay_hours: number | null;
  assignments_created: number;
  assignments_completed_in_window: number;
  assignments_cancelled_in_window: number;
  assignments_overdue_now: number;
  assignment_completion_rate: number | null;
  average_assignment_completion_hours: number | null;
};

export type AssignmentStaffPerformanceMetric = {
  user_id: string;
  display_name: string;
  assignments_created: number;
  assignments_completed_in_window: number;
  assignments_overdue_now: number;
  average_completion_hours: number | null;
};

export type AIAgentPerformanceMetric = {
  agent_slug: string;
  display_name: string;
  tasks_total: number;
  tasks_queued: number;
  tasks_running: number;
  tasks_completed: number;
  tasks_failed: number;
  tasks_cancelled: number;
  success_rate: number | null;
  average_attempts: number | null;
  tasks_requiring_human_review: number;
  provider_attempts: number;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
  average_latency_ms: number | null;
};

export type AITaskTypePerformanceMetric = {
  task_type: string;
  provider_attempts: number;
  successful_attempts: number;
  failed_attempts: number;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
  average_latency_ms: number | null;
};

export type AIPerformanceKPI = {
  tasks_total: number;
  tasks_queued: number;
  tasks_running: number;
  tasks_completed: number;
  tasks_failed: number;
  tasks_cancelled: number;
  task_success_rate: number | null;
  average_attempts_per_task: number | null;
  tasks_requiring_human_review: number;
  provider_attempts: number;
  successful_provider_attempts: number;
  failed_provider_attempts: number;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
  average_latency_ms: number | null;
  by_agent: AIAgentPerformanceMetric[];
  by_task_type: AITaskTypePerformanceMetric[];
};

export type EditorialPerformanceSummary = {
  window_days: number;
  window_start: string;
  generated_at: string;
  editorial: EditorialPerformanceKPI;
  reporters: ReporterPerformanceMetric[];
  sections: NewsSectionPerformanceMetric[];
  assignments_by_staff: AssignmentStaffPerformanceMetric[];
  ai: AIPerformanceKPI;
};

export async function getPerformanceSummary(
  days: 7 | 30 | 90 = 30,
): Promise<EditorialPerformanceSummary> {
  await refreshAccessToken();
  return request<EditorialPerformanceSummary>(
    "/api/performance/summary?days=" + String(days),
  );
}


export type EditorialPerformanceSnapshotListItem = {
  id: string;
  window_days: 7 | 30 | 90;
  window_start: string;
  generated_at: string;
  created_by_user_id: string | null;
  metrics_digest: string;
  created_at: string;
};

export type EditorialPerformanceSnapshot = EditorialPerformanceSnapshotListItem & {
  metrics: EditorialPerformanceSummary;
};

export async function createPerformanceSnapshot(
  days: 7 | 30 | 90,
): Promise<EditorialPerformanceSnapshot> {
  await refreshAccessToken();
  return request<EditorialPerformanceSnapshot>(
    "/api/performance/snapshots?days=" + String(days),
    { method: "POST" },
  );
}

export async function getPerformanceSnapshots(
  limit = 20,
): Promise<EditorialPerformanceSnapshotListItem[]> {
  await refreshAccessToken();
  return request<EditorialPerformanceSnapshotListItem[]>(
    "/api/performance/snapshots?limit=" + String(limit),
  );
}

export async function getPerformanceSnapshot(
  snapshotId: string,
): Promise<EditorialPerformanceSnapshot> {
  await refreshAccessToken();
  return request<EditorialPerformanceSnapshot>(
    "/api/performance/snapshots/" + encodeURIComponent(snapshotId),
  );
}


export async function getPerformanceSnapshotCsv(snapshotId: string): Promise<string> {
  await refreshAccessToken();
  return requestText(
    "/api/performance/snapshots/" + encodeURIComponent(snapshotId) + "/export.csv",
  );
}


export type EditorialPerformanceMetricDelta = {
  metric: string;
  baseline_value: number;
  comparison_value: number;
  absolute_change: number;
  percent_change: number | null;
};

export type EditorialPerformanceSnapshotComparison = {
  baseline: EditorialPerformanceSnapshotListItem;
  comparison: EditorialPerformanceSnapshotListItem;
  metrics: EditorialPerformanceMetricDelta[];
};

export async function comparePerformanceSnapshots(
  baselineId: string,
  comparisonId: string,
): Promise<EditorialPerformanceSnapshotComparison> {
  await refreshAccessToken();
  const params = new URLSearchParams({
    baseline_id: baselineId,
    comparison_id: comparisonId,
  });
  return request<EditorialPerformanceSnapshotComparison>(
    "/api/performance/snapshots/compare?" + params.toString(),
  );
}






export type NewsCommentPublicItem = {
  id: string;
  parent_id: string | null;
  content: string;
  author_label: string;
  created_at: string;
  updated_at: string;
  edited_at: string | null;
};

export type NewsCommentPublicList = {
  items: NewsCommentPublicItem[];
  total: number;
  page: number;
  page_size: number;
};

export type NewsCommentMine = {
  id: string;
  article_slug: string;
  article_title: string;
  parent_id: string | null;
  content: string;
  status: "pending" | "approved" | "rejected" | "hidden" | "reported" | "spam";
  report_count: number;
  moderation_reason: string | null;
  created_at: string;
  updated_at: string;
  edited_at: string | null;
};

export type NewsCommentAdmin = {
  id: string;
  article_slug: string;
  article_title: string;
  author_user_id: string | null;
  author_email: string | null;
  parent_id: string | null;
  content: string;
  status: "pending" | "approved" | "rejected" | "hidden" | "reported" | "spam";
  report_count: number;
  moderation_reason: string | null;
  created_at: string;
  updated_at: string;
  moderated_at: string | null;
};

export type NewsCommentReportAdmin = {
  id: string;
  comment_id: string;
  article_slug: string;
  article_title: string;
  reporter_email: string | null;
  reason: "spam" | "abuse" | "threat" | "privacy" | "misinformation" | "other";
  details: string | null;
  status: "open" | "dismissed" | "actioned";
  created_at: string;
};

export type NewsCommentAppeal = {
  id: string;
  comment_id: string;
  article_slug: string;
  article_title: string;
  appellant_email: string | null;
  reason: string;
  status: "pending" | "accepted" | "rejected";
  reviewer_note: string | null;
  created_at: string;
  reviewed_at: string | null;
};

export async function getPublicNewsComments(
  slug: string,
  page = 1,
  pageSize = 20,
): Promise<NewsCommentPublicList> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  return request<NewsCommentPublicList>(
    "/api/news/" + encodeURIComponent(slug) + "/comments?" + params.toString(),
  );
}

export async function createNewsComment(
  slug: string,
  content: string,
  parentId?: string | null,
): Promise<NewsCommentMine> {
  return request<NewsCommentMine>(
    "/api/news/" + encodeURIComponent(slug) + "/comments",
    {
      method: "POST",
      body: JSON.stringify({ content, parent_id: parentId ?? null }),
    },
  );
}

export async function editNewsComment(
  commentId: string,
  content: string,
): Promise<NewsCommentMine> {
  return request<NewsCommentMine>(
    "/api/comments/" + encodeURIComponent(commentId),
    {
      method: "PATCH",
      body: JSON.stringify({ content }),
    },
  );
}

export async function reportNewsComment(
  commentId: string,
  reason: NewsCommentReportAdmin["reason"],
  details?: string,
): Promise<{ message: string; status: string }> {
  return request<{ message: string; status: string }>(
    "/api/comments/" + encodeURIComponent(commentId) + "/reports",
    {
      method: "POST",
      body: JSON.stringify({ reason, details: details || null }),
    },
  );
}

export async function appealNewsComment(
  commentId: string,
  reason: string,
): Promise<NewsCommentAppeal> {
  return request<NewsCommentAppeal>(
    "/api/comments/" + encodeURIComponent(commentId) + "/appeals",
    {
      method: "POST",
      body: JSON.stringify({ reason }),
    },
  );
}

export async function getMyNewsComments(
  page = 1,
  pageSize = 20,
): Promise<{ items: NewsCommentMine[]; total: number; page: number; page_size: number }> {
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  return request(
    "/api/comments/mine?" + params.toString(),
  );
}

export async function getManagedNewsComment(commentId: string): Promise<NewsCommentAdmin> {
  return request<NewsCommentAdmin>(
    "/api/comments/manage/" + encodeURIComponent(commentId),
  );
}

export async function getManagedNewsComments(
  statusFilter = "pending",
  page = 1,
  pageSize = 30,
): Promise<{ items: NewsCommentAdmin[]; total: number; page: number; page_size: number }> {
  const params = new URLSearchParams({
    status: statusFilter,
    page: String(page),
    page_size: String(pageSize),
  });
  return request(
    "/api/comments/manage?" + params.toString(),
  );
}

export async function moderateNewsComment(
  commentId: string,
  status: "approved" | "rejected" | "hidden" | "spam",
  reason?: string,
): Promise<NewsCommentAdmin> {
  return request<NewsCommentAdmin>(
    "/api/comments/manage/" + encodeURIComponent(commentId),
    {
      method: "PATCH",
      body: JSON.stringify({ status, reason: reason ?? null }),
    },
  );
}

export async function getNewsCommentReports(
  statusFilter = "open",
  page = 1,
  pageSize = 30,
): Promise<{ items: NewsCommentReportAdmin[]; total: number; page: number; page_size: number }> {
  const params = new URLSearchParams({
    status: statusFilter,
    page: String(page),
    page_size: String(pageSize),
  });
  return request("/api/comments/manage/reports?" + params.toString());
}

export async function getNewsCommentAppeals(
  statusFilter = "pending",
  limit = 50,
): Promise<NewsCommentAppeal[]> {
  const params = new URLSearchParams({ status: statusFilter, limit: String(limit) });
  return request("/api/comments/manage/appeals?" + params.toString());
}

export async function reviewNewsCommentAppeal(
  appealId: string,
  status: "accepted" | "rejected",
  reviewerNote: string,
): Promise<NewsCommentAppeal> {
  return request<NewsCommentAppeal>(
    "/api/comments/manage/appeals/" + encodeURIComponent(appealId),
    {
      method: "PATCH",
      body: JSON.stringify({ status, reviewer_note: reviewerNote }),
    },
  );
}


export type NewsCommentUserBlockDto = {
  id: string;
  user_id: string;
  user_email: string | null;
  blocked_by_user_id: string | null;
  reason: string;
  expires_at: string | null;
  lifted_at: string | null;
  lifted_by_user_id: string | null;
  lift_reason: string | null;
  created_at: string;
};

export async function getNewsCommentUserBlocks(
  userId: string,
): Promise<{ items: NewsCommentUserBlockDto[] }> {
  return request<{ items: NewsCommentUserBlockDto[] }>(
    "/api/comments/manage/users/" + encodeURIComponent(userId) + "/blocks",
  );
}

export async function blockUserFromCommenting(
  userId: string,
  reason: string,
  expiresAt?: string | null,
): Promise<NewsCommentUserBlockDto> {
  return request<NewsCommentUserBlockDto>(
    "/api/comments/manage/users/" + encodeURIComponent(userId) + "/blocks",
    {
      method: "POST",
      body: JSON.stringify({ reason, expires_at: expiresAt ?? null }),
    },
  );
}

export async function liftNewsCommentUserBlock(
  blockId: string,
  reason: string,
): Promise<NewsCommentUserBlockDto> {
  return request<NewsCommentUserBlockDto>(
    "/api/comments/manage/blocks/" + encodeURIComponent(blockId) + "/lift",
    {
      method: "POST",
      body: JSON.stringify({ reason }),
    },
  );
}


export type StaffInvitationDto = {
  id: string;
  email: string;
  role_slug: "reporter" | "section_editor" | "fact_checker" | "legal_reviewer" | "editor_in_chief";
  created_by_user_id: string | null;
  accepted_by_user_id: string | null;
  created_at: string;
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  revoke_reason: string | null;
  delivery_status: "sending" | "sent" | "failed" | "unknown";
  delivery_updated_at: string | null;
};

export type StaffInvitationCreatePayload = {
  email: string;
  role_slug: StaffInvitationDto["role_slug"];
  expires_in_days?: number;
};

export async function getStaffInvitations(): Promise<StaffInvitationDto[]> {
  return request<StaffInvitationDto[]>("/api/admin/staff-invitations");
}

export async function createStaffInvitation(
  payload: StaffInvitationCreatePayload,
): Promise<StaffInvitationDto> {
  return request<StaffInvitationDto>("/api/admin/staff-invitations", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function revokeStaffInvitation(
  invitationId: string,
  reason: string,
): Promise<StaffInvitationDto> {
  return request<StaffInvitationDto>(
    "/api/admin/staff-invitations/" + encodeURIComponent(invitationId) + "/revoke",
    {
      method: "POST",
      body: JSON.stringify({ reason }),
    },
  );
}

export async function acceptStaffInvitation(
  token: string,
  password: string,
): Promise<ApiUser> {
  return request<ApiUser>("/api/auth/staff-invitations/accept", {
    method: "POST",
    body: JSON.stringify({ token, password }),
  });
}
