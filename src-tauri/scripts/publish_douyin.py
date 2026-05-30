import sys
import json
import asyncio
import os
import time
import re
from playwright.async_api import async_playwright


async def check_risk_verification(page, step_name):
    """检测并等待抖音安全风控/验证码/短信验证弹窗完成"""
    risk_selectors = [
        ".captcha-verify-container",
        ".verify-captcha-container",
        "#captcha-verify-image",
        ".captcha_verify_container",
        ".captcha-slider",
        ".verify-bar-slide",
        "iframe[src*='verify']",
        ".sms-verify",
        ".sms-code-input",
        "[class*='captcha']",
        "[class*='verify-modal']",
        "[class*='risk-verify']",
        "div:has-text('接收短信验证码')",
    ]
    risk_texts = ["请完成验证", "安全验证", "滑块验证", "验证码", "请通过安全验证", "接收短信验证码"]

    has_risk = False
    triggered_by = ""

    # 1. 快速检查是否触发风控
    for sel in risk_selectors:
        try:
            loc = page.locator(sel).first
            if await loc.is_visible():
                has_risk = True
                triggered_by = f"selector: {sel}"
                break
        except Exception:
            pass

    if not has_risk:
        for text in risk_texts:
            try:
                loc = page.get_by_text(text).first
                if await loc.is_visible():
                    has_risk = True
                    triggered_by = f"text: {text}"
                    break
            except Exception:
                pass

    # 2. 如果触发风控，在终端输出提示并循环等待用户手动解决
    if has_risk:
        print(json.dumps({
            "status": "running",
            "percent": 93,
            "message": f"【风控拦截】检测到抖音触发安全验证/短信验证码（触发源: {triggered_by}）。已拉起浏览器，请在弹出的窗口中手动完成验证（如拖动滑块或输入短信验证码），系统将自动继续发布..."
        }))
        sys.stdout.flush()

        # 循环等待验证通过（即风控元素完全消失）
        max_wait_seconds = 180  # 最多等待 3 分钟
        for i in range(int(max_wait_seconds / 2)):
            await asyncio.sleep(2)
            
            still_risk = False
            for sel in risk_selectors:
                try:
                    loc = page.locator(sel).first
                    if await loc.is_visible():
                        still_risk = True
                        break
                except Exception:
                    pass
            if not still_risk:
                for text in risk_texts:
                    try:
                        loc = page.get_by_text(text).first
                        if await loc.is_visible():
                            still_risk = True
                            break
                    except Exception:
                        pass

            if not still_risk:
                print(json.dumps({
                    "status": "running",
                    "percent": 94,
                    "message": "检测到安全验证已通过，继续发布流程..."
                }))
                sys.stdout.flush()
                await asyncio.sleep(2)
                return

        # 如果超时，则报错退出
        raise Exception(f"安全验证超时，未能在 {max_wait_seconds} 秒内完成人工验证。")


async def close_popups(page):
    """自动关闭页面上可能出现的各种新手引导/提示弹窗"""
    for pop_text in ["我知道了", "我知道啦", "确定", "关闭", "下一步"]:
        try:
            pop_locs = page.locator(f':text("{pop_text}")')
            count = await pop_locs.count()
            for i in range(count):
                loc = pop_locs.nth(i)
                if await loc.is_visible():
                    print(f"自动检测并点击引导弹窗: {pop_text}")
                    await loc.click(force=True, timeout=2000)
                    await asyncio.sleep(0.5)
        except Exception:
            pass


def build_douyin_text(title, content, tags):
    """拼接抖音文案（标题 + 正文 + #话题），并截断至 300 字以内"""
    full_text = ""
    if title.strip():
        full_text += f"【{title.strip()}】\n"
    full_text += content.strip()
    if tags:
        tag_text = " ".join([f"#{t.strip()}" for t in tags if t.strip()])
        if tag_text:
            full_text += f"\n{tag_text}"
    # 抖音文案上限 300 字
    if len(full_text) > 300:
        full_text = full_text[:297] + "..."
    return full_text


async def publish():
    # 1. 从全局变量 task 中读取元数据（由 Rust Sidecar 注入到 exec 的 global 命名空间）
    if 'task' not in globals():
        print(json.dumps({
            "status": "failed",
            "percent": 100,
            "message": "未能从全局上下文中读取到注入的 task 数据！"
        }))
        sys.stdout.flush()
        sys.exit(1)

    meta = globals()['task']

    # 提取发布参数
    cookies_json = meta.get('cookie', '[]')
    title = meta.get('title', '')
    content = meta.get('content', '')
    tags = meta.get('tags', [])
    media_files = meta.get('media_files', [])

    try:
        cookies = json.loads(cookies_json)
    except Exception as e:
        print(json.dumps({
            "status": "failed",
            "percent": 100,
            "message": f"Cookies JSON 解析失败: {str(e)}"
        }))
        sys.stdout.flush()
        sys.exit(1)

    # 判断是视频投稿流还是图文投稿流
    videos = [f for f in media_files if f.lower().endswith(('.mp4', '.mov', '.webm', '.avi', '.flv', '.mkv'))]
    images = [f for f in media_files if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp'))]
    is_video_flow = len(videos) > 0

    # 拼接文案
    full_text = build_douyin_text(title, content, tags)

    print(json.dumps({
        "status": "running",
        "percent": 10,
        "message": f"内容解析完成：{'视频投稿流' if is_video_flow else '图文投稿流'}。文案长度 {len(full_text)} 字。正在初始化 Playwright 浏览器..."
    }))
    sys.stdout.flush()

    async with async_playwright() as p:
        print(json.dumps({
            "status": "running",
            "percent": 20,
            "message": "正在启动 Chromium 浏览器（含反检测参数）..."
        }))
        sys.stdout.flush()

        # 启动浏览器（附加反自动化检测参数）
        browser = await p.chromium.launch(
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ]
        )
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            locale="zh-CN",
        )

        # 注入脚本覆盖 navigator.webdriver 属性
        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
            Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN', 'zh', 'en'] });
            window.chrome = { runtime: {} };
        """)

        # 转换并注入 Cookie 列表
        playwright_cookies = []
        for c in cookies:
            clean_c = {
                "name": c.get("name"),
                "value": c.get("value"),
                "domain": c.get("domain"),
                "path": c.get("path", "/")
            }
            if "expires" in c:
                clean_c["expires"] = c["expires"]
            if "httpOnly" in c:
                clean_c["httpOnly"] = c["httpOnly"]
            if "secure" in c:
                clean_c["secure"] = c["secure"]
            if "sameSite" in c:
                clean_c["sameSite"] = c["sameSite"]
            playwright_cookies.append(clean_c)

        await context.add_cookies(playwright_cookies)
        page = await context.new_page()

        # 用于捕捉网络响应中的作品 ID (aweme_id / item_id)
        captured_ids = []

        async def handle_response(response):
            url = response.url
            if "creator.douyin.com" in url and any(kw in url for kw in ["create", "publish", "mix", "list"]):
                try:
                    text = await response.text()
                    matches = re.findall(r'"(?:aweme_id|item_id|itemId|id)"\s*:\s*"?(\d+)"?', text)
                    for m in matches:
                        if len(m) >= 15:
                            captured_ids.append((url, m))
                except Exception:
                    pass

        page.on("response", handle_response)

        try:
            # ======================== 共同入口：导航至创作者平台上传页 ========================
            target_url = "https://creator.douyin.com/creator-micro/content/upload"
            print(json.dumps({
                "status": "running",
                "percent": 35,
                "message": f"已注入 Cookies 和反检测脚本，正在打开抖音创作者上传页面..."
            }))
            sys.stdout.flush()

            await page.goto(target_url, wait_until="domcontentloaded")
            await asyncio.sleep(5)  # 抖音页面加载较慢，给予充足时间
            await check_risk_verification(page, "打开上传页面")

            # 校验登录状态（是否被跳转至登录页）
            current_url = page.url
            if "login" in current_url or "passport" in current_url or "sso" in current_url:
                raise Exception("登录校验失败：抖音登录态已失效或 Cookie 无效，请重新绑定账号。")

            # 二次校验：检测页面上是否有登录按钮
            login_indicators = ['text="登录"', 'text="立即登录"', '.login-btn', '[class*="login-guide"]']
            for indicator in login_indicators:
                try:
                    if await page.locator(indicator).first.is_visible():
                        raise Exception("登录校验失败：抖音页面显示登录入口，Cookie 可能已过期。")
                except Exception as e:
                    if "登录校验失败" in str(e):
                        raise e

            print(json.dumps({
                "status": "running",
                "percent": 45,
                "message": "已确认登录状态有效，正在准备上传素材..."
            }))
            sys.stdout.flush()

            # 自动关闭任何新手引导/提示弹窗
            await close_popups(page)

            if is_video_flow:
                # ======================== 视频投稿流程 ========================
                video_path = videos[0]
                if not os.path.exists(video_path):
                    raise FileNotFoundError(f"找不到本地视频文件: {video_path}")

                print(json.dumps({
                    "status": "running",
                    "percent": 50,
                    "message": f"开始视频投稿流程，上传视频: {os.path.basename(video_path)}..."
                }))
                sys.stdout.flush()

                # 定位隐藏的 file input（抖音上传区域为自定义组件，底层有 input[type="file"]）
                await page.wait_for_selector('input[type="file"][accept*="video"]', state="attached", timeout=20000)
                file_input = page.locator('input[type="file"][accept*="video"]').first
                await file_input.set_input_files(video_path)

                await asyncio.sleep(5)
                await check_risk_verification(page, "上传视频文件")

                print(json.dumps({
                    "status": "running",
                    "percent": 60,
                    "message": "视频已开始上传，正在填写文案信息..."
                }))
                sys.stdout.flush()

                # 等待文案编辑区域出现
                await asyncio.sleep(5)

                # 填写文案（抖音的文案输入框通常是 contenteditable div 或带 placeholder 的编辑器）
                editor = None
                editor_candidates = [
                    '[data-e2e="video-desc-input"]',
                    '[data-e2e="video-desc"]',
                    'div[contenteditable="true"]',
                    '.notranslate[contenteditable="true"]',
                    '[class*="editor-kit"] [contenteditable="true"]',
                    '[class*="desc-input"]',
                    '[class*="video-desc"]',
                ]
                for sel in editor_candidates:
                    try:
                        loc = page.locator(sel).first
                        if await loc.is_visible():
                            editor = loc
                            break
                    except Exception:
                        continue

                if not editor:
                    # 降级方案：等待并尝试通过 placeholder 文本定位
                    try:
                        editor = page.get_by_placeholder("填写作品标题").first
                        if not await editor.is_visible():
                            editor = page.get_by_placeholder("添加作品描述").first
                    except Exception:
                        pass

                is_editor_visible = False
                if editor:
                    try:
                        is_editor_visible = await editor.is_visible()
                    except Exception:
                        pass

                if editor and is_editor_visible:
                    await editor.click()
                    await asyncio.sleep(0.5)
                    # 先清空默认文本
                    await page.keyboard.press("Meta+a")
                    await asyncio.sleep(0.2)
                    # 逐字符输入以模拟人类行为
                    await page.keyboard.type(full_text, delay=30)
                    await asyncio.sleep(1)
                    print(json.dumps({
                        "status": "running",
                        "percent": 70,
                        "message": f"文案录入完成（{len(full_text)} 字）"
                    }))
                    sys.stdout.flush()
                else:
                    print(json.dumps({
                        "status": "running",
                        "percent": 65,
                        "message": "警告：未能定位到文案输入框，将尝试使用默认文案发布"
                    }))
                    sys.stdout.flush()

                await check_risk_verification(page, "填写文案")

                # 等待视频上传完成（轮询发布按钮状态）
                print(json.dumps({
                    "status": "running",
                    "percent": 80,
                    "message": "文案填写完毕，正在等待视频上传完成..."
                }))
                sys.stdout.flush()

                publish_btn_ready = False
                for attempt in range(36):  # 最大等待 6 分钟 (36 * 10s)
                    await check_risk_verification(page, "视频上传等待")

                    # 方法1：检查发布按钮是否已解除 disabled 状态
                    publish_btn = None
                    btn_candidates = [
                        'button:has-text("发布")',
                        '[data-e2e="publish-button"]',
                        '[class*="publish"] button',
                        'button[class*="primary"]:has-text("发布")',
                    ]
                    for sel in btn_candidates:
                        try:
                            loc = page.locator(sel).first
                            if await loc.is_visible():
                                disabled = await loc.get_attribute("disabled")
                                aria_disabled = await loc.get_attribute("aria-disabled")
                                if disabled is None and aria_disabled != "true":
                                    publish_btn = loc
                                    publish_btn_ready = True
                                break
                        except Exception:
                            continue

                    if publish_btn_ready:
                        break

                    # 方法2：检查页面上是否显示上传成功/完成文本
                    try:
                        page_text = await page.inner_text("body")
                        if any(kw in page_text for kw in ["上传成功", "上传完成", "重新上传"]):
                            publish_btn_ready = True
                            break
                    except Exception:
                        pass

                    await asyncio.sleep(10)

                if not publish_btn_ready:
                    print(json.dumps({
                        "status": "running",
                        "percent": 85,
                        "message": "未检测到明确的上传完成信号，尝试直接点击发布按钮..."
                    }))
                    sys.stdout.flush()

                # 点击发布按钮
                publish_btn = None
                for sel in [
                    page.get_by_role("button", name="发布", exact=True),
                    'button:text-is("发布")',
                    'button[class*="primary"]:text-is("发布")',
                    '[data-e2e="publish-button"]',
                    'button:has-text("发布")',
                ]:
                    try:
                        if isinstance(sel, str):
                            loc = page.locator(sel).first
                        else:
                            loc = sel.first if hasattr(sel, 'first') else sel
                        if await loc.is_visible():
                            publish_btn = loc
                            break
                    except Exception:
                        continue

                if publish_btn:
                    await publish_btn.click()
                    print(json.dumps({
                        "status": "running",
                        "percent": 92,
                        "message": "已点击发布按钮，正在处理可能弹出的二次确认..."
                    }))
                    sys.stdout.flush()

                    # 自动处理发布后的二次确认弹窗
                    await asyncio.sleep(2)
                    for confirm_text in ["确认", "确定", "发布", "同意"]:
                        try:
                            # 仅选择弹出对话框/模态框中的“确认/确定/发布”按钮
                            btn = page.locator(f'div[role="dialog"] button:has-text("{confirm_text}")').first
                            if await btn.is_visible() and not await btn.get_attribute("disabled"):
                                print(f"发现视频二次确认弹窗，点击: {confirm_text}")
                                await btn.click()
                                await asyncio.sleep(1)
                                break
                        except Exception:
                            pass
                        try:
                            # 备用方案：全局寻找匹配按钮
                            btn = page.get_by_role("button", name=confirm_text, exact=True).first
                            if await btn.is_visible() and not await btn.get_attribute("disabled"):
                                print(f"发现可能得视频二次确认按钮，点击: {confirm_text}")
                                await btn.click()
                                await asyncio.sleep(1)
                                break
                        except Exception:
                            pass

                    await asyncio.sleep(8)
                else:
                    raise Exception("无法定位到抖音视频『发布』按钮")

                await check_risk_verification(page, "点击发布后")

            else:
                # ======================== 图文投稿流程 ========================
                images_to_upload = images[:9]  # 保持与其他平台一致的 9 张限制

                if not images_to_upload:
                    raise Exception("图文投稿流程需要至少 1 张图片，但未检测到有效的图片文件。")

                print(json.dumps({
                    "status": "running",
                    "percent": 50,
                    "message": f"开始图文投稿流程，上传 {len(images_to_upload)} 张图片..."
                }))
                sys.stdout.flush()

                # 切换到图文发布模式（抖音上传页面默认可能是视频模式）
                # 尝试点击"图文"标签切换
                try:
                    # 在切换 Tab 前，再次尝试清理一次弹窗
                    await close_popups(page)

                    image_tab = None
                    tab_candidates = [
                        'text="发布图文"',
                        'div[role="tab"]:has-text("发布图文")',
                        'div[role="tab"]:has-text("图文")',
                        'span:has-text("图文")',
                        '[data-e2e="upload-tab-image"]',
                        '[class*="tab"]:has-text("图文")',
                    ]
                    
                    # 轮询等待 Tab 按钮出现并可见
                    for attempt in range(12):
                        for sel in tab_candidates:
                            try:
                                loc = page.locator(sel).first
                                if await loc.is_visible():
                                    image_tab = loc
                                    print(f"找到图文 Tab 匹配项（选择器: {sel}，尝试第 {attempt+1} 次）")
                                    break
                            except Exception:
                                pass
                        if image_tab:
                            break
                        await asyncio.sleep(1)

                    if not image_tab:
                        # 尝试使用 get_by_text
                        try:
                            loc = page.get_by_text("发布图文").first
                            if await loc.is_visible():
                                image_tab = loc
                                print("使用 get_by_text('发布图文') 找到图文 Tab")
                        except Exception:
                            pass

                    if image_tab:
                        try:
                            await image_tab.click(timeout=5000)
                            print("已调用 click() 切换图文 Tab")
                        except Exception as click_err:
                            print(f"点击图文 Tab 失败: {str(click_err)}，尝试 force=True 点击")
                            await image_tab.click(force=True, timeout=5000)
                        
                        await asyncio.sleep(3)
                        # 保存切换后的截图以供调试
                        switch_screenshot = "/Users/tommy/.gemini/antigravity/brain/5f5911c3-c1f9-4cb0-a3db-e0c26042f634/douyin_switch_tab_screenshot.png"
                        await page.screenshot(path=switch_screenshot)
                        print(json.dumps({
                            "status": "running",
                            "percent": 55,
                            "message": "已切换到图文投稿模式，已保存切换截图至 douyin_switch_tab_screenshot.png"
                        }))
                        sys.stdout.flush()
                    else:
                        raise Exception("无法定位到任何可见的『发布图文』选项卡，可能页面未加载完毕或布局发生变化。")
                except Exception as tab_err:
                    raise Exception(f"切换图文模式失败: {str(tab_err)}")

                # 定位文件上传 input 并上传图片
                await page.wait_for_selector('input[type="file"][accept*="image"]', state="attached", timeout=20000)
                file_input = page.locator('input[type="file"][accept*="image"]').first

                # 验证所有文件路径存在
                valid_images = [img for img in images_to_upload if os.path.exists(img)]
                if not valid_images:
                    raise FileNotFoundError("所有指定的图片文件均不存在。")

                await file_input.set_input_files(valid_images)
                await asyncio.sleep(12)
                await check_risk_verification(page, "上传图片")

                print(json.dumps({
                    "status": "running",
                    "percent": 65,
                    "message": f"已上传 {len(valid_images)} 张图片，正在填写文案..."
                }))
                sys.stdout.flush()

                # 填写文案（与视频流相同的逻辑）
                editor = None
                editor_candidates = [
                    '[data-e2e="video-desc-input"]',
                    '[data-e2e="video-desc"]',
                    'div[contenteditable="true"]',
                    '.notranslate[contenteditable="true"]',
                    '[class*="editor-kit"] [contenteditable="true"]',
                    '[class*="desc-input"]',
                ]
                for sel in editor_candidates:
                    try:
                        loc = page.locator(sel).first
                        if await loc.is_visible():
                            editor = loc
                            break
                    except Exception:
                        continue

                if not editor:
                    try:
                        editor = page.get_by_placeholder("填写作品标题").first
                        if not await editor.is_visible():
                            editor = page.get_by_placeholder("添加作品描述").first
                    except Exception:
                        pass

                is_editor_visible = False
                if editor:
                    try:
                        is_editor_visible = await editor.is_visible()
                    except Exception:
                        pass

                if editor and is_editor_visible:
                    await editor.click()
                    await asyncio.sleep(0.5)
                    await page.keyboard.press("Meta+a")
                    await asyncio.sleep(0.2)
                    await page.keyboard.type(full_text, delay=30)
                    await asyncio.sleep(1)
                    print(json.dumps({
                        "status": "running",
                        "percent": 75,
                        "message": f"文案录入完成（{len(full_text)} 字）"
                    }))
                    sys.stdout.flush()
                else:
                    print(json.dumps({
                        "status": "running",
                        "percent": 70,
                        "message": "警告：未能定位到文案输入框，将尝试使用默认文案发布"
                    }))
                    sys.stdout.flush()

                await check_risk_verification(page, "填写文案")

                # 等待图片上传完成
                await asyncio.sleep(5)

                # 点击发布按钮
                print(json.dumps({
                    "status": "running",
                    "percent": 88,
                    "message": "图文素材准备就绪，正在点击发布..."
                }))
                sys.stdout.flush()

                publish_btn = None
                for sel in [
                    page.get_by_role("button", name="发布", exact=True),
                    'button:text-is("发布")',
                    'button[class*="primary"]:text-is("发布")',
                    '[data-e2e="publish-button"]',
                    'button:has-text("发布")',
                ]:
                    try:
                        if isinstance(sel, str):
                            loc = page.locator(sel).first
                        else:
                            loc = sel.first if hasattr(sel, 'first') else sel
                        if await loc.is_visible():
                            publish_btn = loc
                            break
                    except Exception:
                        continue

                if publish_btn:
                    # 等待按钮可用
                    for _ in range(10):
                        disabled = await publish_btn.get_attribute("disabled")
                        aria_disabled = await publish_btn.get_attribute("aria-disabled")
                        if disabled is None and aria_disabled != "true":
                            break
                        await asyncio.sleep(2)

                    await publish_btn.click()
                    print(json.dumps({
                        "status": "running",
                        "percent": 92,
                        "message": "已点击发布按钮，正在处理可能弹出的二次确认并捕获页面状态..."
                    }))
                    sys.stdout.flush()

                    await asyncio.sleep(2)
                    await page.screenshot(path="/Users/tommy/.gemini/antigravity/brain/5f5911c3-c1f9-4cb0-a3db-e0c26042f634/douyin_after_click_publish_1.png")

                    # 自动处理可能出现的二次确认弹窗
                    for confirm_text in ["确认", "确定", "发布", "同意"]:
                        try:
                            btn = page.locator(f'div[role="dialog"] button:has-text("{confirm_text}")').first
                            if await btn.is_visible() and not await btn.get_attribute("disabled"):
                                print(f"发现图文二次确认弹窗，点击: {confirm_text}")
                                await btn.click()
                                await asyncio.sleep(1)
                                break
                        except Exception:
                            pass
                        try:
                            btn = page.get_by_role("button", name=confirm_text, exact=True).first
                            if await btn.is_visible() and not await btn.get_attribute("disabled"):
                                print(f"发现可能得图文二次确认按钮，点击: {confirm_text}")
                                await btn.click()
                                await asyncio.sleep(1)
                                break
                        except Exception:
                            pass

                    await asyncio.sleep(8)
                    await page.screenshot(path="/Users/tommy/.gemini/antigravity/brain/5f5911c3-c1f9-4cb0-a3db-e0c26042f634/douyin_after_click_publish_2.png")
                else:
                    raise Exception("无法定位到抖音图文『发布』按钮")

                await check_risk_verification(page, "点击发布后")

            # ======================== 获取发布结果 ========================
            publish_url = "https://creator.douyin.com/creator-micro/content/manage"
            post_id = f"douyin_{int(time.time())}"
            target_route = "video" if is_video_flow else "note"

            # 尝试从页面、网络拦截或 URL 中提取作品 ID (aweme_id)
            try:
                # 优先跳转到内容管理页面，不仅能触发作品列表 API 还能用于兜底
                manage_url = "https://creator.douyin.com/creator-micro/content/manage"
                print(json.dumps({
                    "status": "running",
                    "percent": 95,
                    "message": "正在跳转至内容管理页面以获取最新作品 ID..."
                }))
                sys.stdout.flush()
                await page.goto(manage_url, wait_until="domcontentloaded")
                await asyncio.sleep(6) # 留出充裕时间让列表 API 加载完毕

                aweme_id = None

                # 优先级1：从创建/发布接口响应中提取
                create_ids = [m for url, m in captured_ids if "create" in url or "publish" in url]
                if create_ids:
                    aweme_id = create_ids[-1]
                    print(f"从创建接口响应中提取到作品 ID: {aweme_id}")

                # 优先级2：从作品列表/内容管理接口中提取最新的第一个
                if not aweme_id:
                    list_ids = [m for url, m in captured_ids if "list" in url or "mix" in url or "manage" in url or "content" in url]
                    if list_ids:
                        aweme_id = list_ids[0]
                        print(f"从作品列表接口响应中提取到作品 ID: {aweme_id}")

                # 优先级3：从任何捕获的响应中取最新的
                if not aweme_id and captured_ids:
                    aweme_id = captured_ids[-1][1]
                    print(f"从所有拦截到的响应中提取到作品 ID: {aweme_id}")

                # 优先级4：从当前 URL 匹配
                if not aweme_id:
                    current_url = page.url
                    aweme_match = re.search(r'(?:video|note)/(\d+)', current_url)
                    if aweme_match:
                        aweme_id = aweme_match.group(1)
                        print(f"从当前 URL 中提取到作品 ID: {aweme_id}")

                # 优先级5：从页面的 <a> 链接中提取
                if not aweme_id:
                    links = await page.locator("a").all()
                    for link in links:
                        href = await link.get_attribute("href") or ""
                        match = re.search(r'(?:video|note)/(\d+)', href)
                        if match:
                            aweme_id = match.group(1)
                            print(f"从页面超链接中匹配到作品 ID: {aweme_id}")
                            break

                if aweme_id:
                    publish_url = f"https://www.douyin.com/{target_route}/{aweme_id}"
                    post_id = aweme_id
                else:
                    print("未能通过任何方式捕获到作品 ID，使用管理页作为兜底。")

                print(json.dumps({
                    "status": "running",
                    "percent": 98,
                    "message": f"成功获取作品链接: {publish_url}"
                }))
                sys.stdout.flush()
            except Exception as e_get_url:
                print(json.dumps({
                    "status": "running",
                    "percent": 97,
                    "message": f"未能精确获取作品链接，退回默认地址: {str(e_get_url)}"
                }))
                sys.stdout.flush()

        except Exception as e_inner:
            # 出错截图
            screenshot_path = "/Users/tommy/.gemini/antigravity/brain/5f5911c3-c1f9-4cb0-a3db-e0c26042f634/douyin_debug_screenshot.png"
            try:
                await page.screenshot(path=screenshot_path)
                print(json.dumps({
                    "status": "running",
                    "percent": 99,
                    "message": "已保存运行错误截图至 douyin_debug_screenshot.png"
                }))
                sys.stdout.flush()
            except Exception:
                pass

            # 检查是否为登录态失效问题
            is_logged_out = False
            for indicator in ['text="登录"', '.login-btn', '[class*="login"]']:
                try:
                    if await page.locator(indicator).first.is_visible():
                        is_logged_out = True
                        break
                except Exception:
                    pass

            if is_logged_out or "login" in page.url or "passport" in page.url:
                raise Exception("登录校验失败：抖音登录态已失效或未登录。已截图至 douyin_debug_screenshot.png")
            else:
                raise e_inner

        # 成功输出
        print(json.dumps({
            "status": "success",
            "percent": 100,
            "message": "抖音内容发布成功！",
            "publish_url": publish_url,
            "post_id": post_id
        }))
        sys.stdout.flush()

        await browser.close()

try:
    asyncio.run(publish())
except Exception as e:
    print(json.dumps({
        "status": "failed",
        "percent": 100,
        "message": f"抖音自动发布运行失败: {str(e)}"
    }))
    sys.stdout.flush()
    sys.exit(1)
