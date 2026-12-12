import { expect, test, type Page } from "@playwright/test";

// Keep the two questions and the cited passage aligned with apps/api/examples/grok_citations.py.
const fare = "How much does it cost to use the Lantern Library book cart?";
const schedule = "When does the Lantern Library book cart leave?";
const scheduleRequest = { question: schedule, model_id: 7, confirm_send: true };
const evidence = [{
  index: 1, label: "S1", document: "book-cart.txt", chunk_index: 0, score: 0.9,
  content: "The Lantern Library book cart leaves at 09:40 every Tuesday.",
}];
const bases = "/api/knowledge-bases";
const models = [
  { id: 3, model: "grok-4", provider: "xAI mock" },
  { id: 7, model: "grok-4.3", provider: "xAI mock" },
];
const libraries = [
  { id: 12, name: "Lantern Library", status: "ready", document_count: 2, chunk_count: 2 },
  { id: 23, name: "Town Archive", status: "ready", document_count: 1, chunk_count: 1 },
];
const fixtures = new Map<string, unknown>([
  ["/health", { status: "ok" }],
  [bases, libraries],
  [`${bases}/12/documents`, ["book-cart.txt", "reading-room.txt"].map((filename, id) => ({
    id: id + 1, kb_id: 12, filename, parse_status: "parsed", chunk_count: 1,
  }))],
  [`${bases}/23/documents`, [{ id: 3, kb_id: 23, filename: "archive.txt", parse_status: "parsed", chunk_count: 1 }]],
  [`${bases}/grok-models`, models],
]);

async function authorizeGrok(page: Page, baseURL: string | undefined, { initialQuestion = fare, failFirst = false } = {}) {
  const posts: unknown[] = [];
  // Only the local Next.js pages and assets may reach a server.
  await page.context().route("**/*", async (route) => {
    const request = route.request();
    const { origin, pathname } = new URL(request.url());
    if (origin === baseURL && request.method() === "GET") {
      if (fixtures.has(pathname)) return route.fulfill({ json: fixtures.get(pathname) });
      if (pathname.startsWith("/_next/") || ["/demo", "/knowledge", "/favicon.ico"].includes(pathname)) {
        return route.continue();
      }
    }
    if (origin === baseURL && request.method() === "POST" && pathname === `${bases}/12/query/grok`) {
      posts.push(request.postDataJSON());
      if (failFirst && posts.length === 1) {
        return route.fulfill({ status: 502, json: { detail: "Grok 调用失败或未返回有效引用；没有改用其他模型。" } });
      }
      return route.fulfill({ json: {
        mode: "grok", status: "answered", model: "grok-4.3", remote_called: true,
        answer: "Tuesday 09:40 [S1]", citations: evidence, evidence,
      } });
    }
    await route.abort();
    throw new Error(`Unexpected request: ${request.method()} ${origin}${pathname}`);
  });

  await page.goto("/demo");
  await page.getByRole("link", { name: /Knowledge RAG/ }).click();
  await expect(page).toHaveURL("/knowledge");
  await page.getByRole("button", { name: /Lantern Library/ }).click();
  const mode = page.getByRole("combobox", { name: "回答方式" });
  const model = page.getByRole("combobox", { name: "xAI 模型" });
  await mode.selectOption({ label: "Grok 引用问答" });
  await model.selectOption({ label: "grok-4.3 · xAI mock" });
  const question = page.getByRole("textbox", { name: "知识库问题" });
  const consent = page.getByRole("checkbox", { name: /我同意本次/ });
  const send = page.getByRole("button", { name: "发送给 Grok" });
  await question.fill(initialQuestion);
  await expect(send).toBeDisabled();
  await consent.check();
  await expect(consent).toBeChecked();
  await expect(send).toBeEnabled();
  expect(posts).toHaveLength(0);
  return { mode, model, question, consent, send, posts };
}

test("editing the question requires fresh consent before one cited Grok request", async ({ page, baseURL }) => {
  const { question, consent, send, posts } = await authorizeGrok(page, baseURL);
  await question.fill(schedule);
  await expect(question).toHaveValue(schedule);
  await expect(consent).not.toBeChecked();
  await expect(send).toBeDisabled();
  await question.press("Enter");
  expect(posts).toHaveLength(0);

  await consent.check();
  await expect(send).toBeEnabled();
  expect(posts).toHaveLength(0);
  await send.click();
  await expect(page.getByText("Tuesday 09:40 [S1]", { exact: true })).toBeVisible();
  await expect(consent).toBeEnabled();
  await expect(consent).not.toBeChecked();
  await expect(send).toBeDisabled();
  const citation = page.getByRole("article");
  await expect(citation).toHaveCount(1);
  await expect(citation.getByText("[S1] · book-cart.txt · 切片 0", { exact: true })).toBeVisible();
  await expect(citation.getByText("The Lantern Library book cart leaves at 09:40 every Tuesday.", { exact: true })).toBeVisible();
  expect(posts).toEqual([scheduleRequest]);
});

for (const change of ["model", "knowledge base", "answer mode"]) {
  test(`switching the ${change} clears Grok consent without sending`, async ({ page, baseURL }) => {
    const { mode, model, question, consent, send, posts } = await authorizeGrok(page, baseURL);
    if (change === "model") {
      await model.selectOption({ label: "grok-4 · xAI mock" });
      await expect(model).toHaveValue("3");
      await expect(page.getByRole("status")).toContainText("每次发送都需要单独授权");
    } else if (change === "knowledge base") {
      await page.getByRole("button", { name: /Town Archive/ }).click();
      await expect(page.getByText("archive.txt", { exact: true })).toBeVisible();
    } else {
      await mode.selectOption({ label: "检索答案（默认）" });
      await expect(consent).toBeHidden();
      await mode.selectOption({ label: "Grok 引用问答" });
      // Reselecting the model also resets consent, so check before doing so.
      await expect(consent).toBeVisible();
      await expect(consent).not.toBeChecked();
      await model.selectOption({ label: "grok-4.3 · xAI mock" });
    }
    await expect(consent).toBeEnabled();
    await expect(consent).not.toBeChecked();
    await expect(send).toBeDisabled();
    await question.press("Enter");
    expect(posts).toHaveLength(0);
  });
}

for (const action of ["creation", "refresh"]) {
  test(`automatic knowledge base switch after ${action} clears consent`, async ({ page, baseURL }) => {
    const { consent, send, posts } = await authorizeGrok(page, baseURL);
    if (action === "creation") {
      const created = { id: 31, name: "New library", status: "ready", document_count: 0, chunk_count: 0 };
      await page.route(`${baseURL}${bases}`, (route) => route.request().method() === "POST"
        ? route.fulfill({ status: 201, json: created })
        : route.fulfill({ json: [...libraries, created] }));
      await page.route(`${baseURL}${bases}/31/documents`, (route) => route.fulfill({ json: [] }));
      await page.getByPlaceholder("新知识库名称").fill(created.name);
      await page.getByRole("button", { name: "创建知识库" }).click();
      await expect(page.getByText("当前知识库：31", { exact: true })).toBeVisible();
    } else {
      // The current base disappeared after the last list request.
      await page.route(`${baseURL}${bases}`, (route) => route.fulfill({ json: [libraries[1]] }));
      await page.getByRole("button", { name: "刷新" }).first().click();
      await expect(page.getByText("archive.txt", { exact: true })).toBeVisible();
    }
    await expect(consent).toBeEnabled();
    await expect(consent).not.toBeChecked();
    await expect(send).toBeDisabled();
    expect(posts).toHaveLength(0);
  });
}

test("a late refresh cannot carry consent from an intervening selection", async ({ page, baseURL }) => {
  const { consent, send, posts } = await authorizeGrok(page, baseURL);
  let release!: () => void;
  const hold = new Promise<void>((resolve) => { release = resolve; });
  await page.route(`${baseURL}${bases}`, async (route) => {
    await hold;
    await route.fulfill({ json: [libraries[0]] });
  });
  const pending = page.waitForRequest(`${baseURL}${bases}`);
  await page.getByRole("button", { name: "刷新" }).first().click();
  await pending;
  await page.getByRole("button", { name: /Town Archive/ }).click();
  await expect(page.getByText("archive.txt", { exact: true })).toBeVisible();
  await consent.check();
  await expect(send).toBeEnabled();
  release();
  await expect(page.getByText("当前知识库：12", { exact: true })).toBeVisible();
  await expect(consent).not.toBeChecked();
  await expect(send).toBeDisabled();
  expect(posts).toHaveLength(0);
});

test("a failed Grok request needs new consent for a retry", async ({ page, baseURL }) => {
  const { question, consent, send, posts } = await authorizeGrok(page, baseURL, {
    initialQuestion: schedule, failFirst: true,
  });
  await send.click();
  await expect(page.getByRole("status")).toContainText("Grok 调用失败");
  await expect(page.getByRole("article")).toHaveCount(0);
  await expect(consent).not.toBeChecked();
  await expect(send).toBeDisabled();
  await question.press("Enter");
  expect(posts).toEqual([scheduleRequest]);

  await consent.check();
  await expect(send).toBeEnabled();
  expect(posts).toEqual([scheduleRequest]);
  await send.click();
  await expect(page.getByText("Tuesday 09:40 [S1]", { exact: true })).toBeVisible();
  await expect(consent).not.toBeChecked();
  await expect(send).toBeDisabled();
  expect(posts).toEqual([scheduleRequest, scheduleRequest]);
});
