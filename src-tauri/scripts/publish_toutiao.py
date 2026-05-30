import sys
import json
import asyncio
import os
import time
import re
from playwright.async_api import async_playwright


async def check_risk_verification(page, step_name):
    """检测并等待今日头条安全风控/验证码弹窗完成（支持全 Frame 扫描）"""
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
        "[class*='verify-modal']"
    ]
    risk_texts = ["请完成验证", "安全验证", "滑块验证", "验证码", "请通过安全验证", "滑动验证"]

    has_risk = False
    triggered_by = ""

    # 1. 快速检查是否触发风控（扫描所有 Frame）
    targets = [page] + page.frames
    for target in targets:
        for sel in risk_selectors:
            try:
                loc = target.locator(sel).first
                if await loc.is_visible():
                    has_risk = True
                    triggered_by = f"frame({target.name or target.url}) selector: {sel}"
                    break
            except Exception:
                pass
        if has_risk:
            break

        for text in risk_texts:
            try:
                loc = target.get_by_text(text).first
                if await loc.is_visible():
                    has_risk = True
                    triggered_by = f"frame({target.name or target.url}) text: {text}"
                    break
            except Exception:
                pass
        if has_risk:
            break

    # 2. 如果触发风控，在终端输出提示并循环等待用户手动解决
    if has_risk:
        print(json.dumps({
            "status": "running",
            "percent": 93,
            "message": f"【风控拦截】检测到今日头条触发安全验证（触发源: {triggered_by}）。已拉起浏览器，请在弹出的窗口中手动完成验证（如拖动滑块或输入验证码），系统将自动继续发布..."
        }))
        sys.stdout.flush()

        # 循环等待验证通过（即所有 Frame 中的风控元素完全消失）
        max_wait_seconds = 180  # 最多等待 3 分钟
        for i in range(int(max_wait_seconds / 2)):
            await asyncio.sleep(2)
            
            still_risk = False
            current_targets = [page] + page.frames
            for target in current_targets:
                for sel in risk_selectors:
                    try:
                        loc = target.locator(sel).first
                        if await loc.is_visible():
                            still_risk = True
                            break
                    except Exception:
                        pass
                if still_risk:
                    break

                for text in risk_texts:
                    try:
                        loc = target.get_by_text(text).first
                        if await loc.is_visible():
                            still_risk = True
                            break
                    except Exception:
                        pass
                if still_risk:
                    break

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
    """自动关闭任何新手引导/提示弹窗/活动推广"""
    # 1. 用 JS 强制移除可能拦截点击的抽屉 mask 和辅助面板，防止遮挡编辑区
    try:
        await page.evaluate("""() => {
            ['.byte-drawer-wrapper', '.byte-drawer-mask', '.byte-drawer', '[class*="drawer-wrapper"]', '[class*="drawer-mask"]'].forEach(sel => {
                document.querySelectorAll(sel).forEach(el => el.remove());
            });
        }""")
    except Exception:
        pass

    # 2. 定位普通弹窗按钮并点击
    pop_texts = ["我知道了", "我知道啦", "确定", "关闭", "下一步"]
    for text in pop_texts:
        try:
            pop_locs = page.locator(f':text("{text}")')
            count = await pop_locs.count()
            for i in range(count):
                loc = pop_locs.nth(i)
                if await loc.is_visible():
                    print(f"自动检测并点击今日头条引导弹窗: {text}")
                    await loc.click(force=True, timeout=2000)
                    await asyncio.sleep(0.5)
        except Exception:
            pass


def build_toutiao_text(title, content, tags):
    """拼接今日头条微头条文案并截断至 2000 字"""
    full_text = ""
    if title.strip():
        full_text += f"【{title.strip()}】\n"
    full_text += content.strip()
    if tags:
        tag_text = " ".join([f"#{t.strip()}#" for t in tags if t.strip()])
        if tag_text:
            full_text += f"\n{tag_text}"
            
    if len(full_text) > 2000:
        full_text = full_text[:1997] + "..."
    return full_text


async def publish():
    # 1. 读取 Rust 注入的 task 配置
    if 'task' not in globals():
        print(json.dumps({
            "status": "failed",
            "percent": 100,
            "message": "未能从全局上下文中读取到注入的 task 数据！"
        }))
        sys.stdout.flush()
        sys.exit(1)

    meta = globals()['task']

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

    # 区分视频投稿流还是微头条图文流
    videos = [f for f in media_files if f.lower().endswith(('.mp4', '.mov', '.webm', '.avi', '.flv', '.mkv'))]
    images = [f for f in media_files if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp'))]
    is_video_flow = len(videos) > 0

    full_text = build_toutiao_text(title, content, tags)

    print(json.dumps({
        "status": "running",
        "percent": 10,
        "message": f"内容解析完成：{'视频投稿流' if is_video_flow else '微头条图文流'}。字数 {len(full_text)} 字。正在启动 Playwright 浏览器..."
    }))
    sys.stdout.flush()

    async with async_playwright() as p:
        print(json.dumps({
            "status": "running",
            "percent": 25,
            "message": "正在启动 Chromium 浏览器..."
        }))
        sys.stdout.flush()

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

        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
            Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN', 'zh'] });
        """)

        # 注入 Cookie 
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

        # 注册网络拦截，捕获新微头条 ID 或视频 item_id
        captured_ids = []

        async def handle_response(response):
            url = response.url
            if "toutiao.com" in url and any(kw in url for kw in ["publish", "create", "list", "content"]):
                try:
                    text = await response.text()
                    matches = re.findall(r'"(?:id|item_id|group_id|id_str)"\s*:\s*"?(\d+)"?', text)
                    for m in matches:
                        if len(m) >= 15:
                            captured_ids.append((url, m))
                except Exception:
                    pass

        page.on("response", handle_response)

        try:
            if is_video_flow:
                # ======================== 视频投稿流程 ========================
                target_url = "https://mp.toutiao.com/profile_v4/video/publish"
                print(json.dumps({
                    "status": "running",
                    "percent": 40,
                    "message": f"已注入 Cookies，正在打开今日头条视频发布页: {target_url}..."
                }))
                sys.stdout.flush()

                await page.goto(target_url, wait_until="domcontentloaded")
                await asyncio.sleep(5)
                await check_risk_verification(page, "打开视频上传页面")

                if "login" in page.url:
                    raise Exception("登录校验失败：今日头条登录态已失效，请重新绑定账号。")

                # 上传视频
                await page.wait_for_selector('input[type="file"]', state="attached", timeout=20000)
                file_input = page.locator('input[type="file"]').first

                video_path = videos[0]
                if not os.path.exists(video_path):
                    raise FileNotFoundError(f"找不到本地视频素材: {video_path}")

                await file_input.set_input_files(video_path)
                await asyncio.sleep(6)
                await check_risk_verification(page, "上传视频文件")

                print(json.dumps({
                    "status": "running",
                    "percent": 60,
                    "message": "视频已开始上传，正在填写标题与简介..."
                }))
                sys.stdout.flush()

                # 录入视频标题
                title_input = None
                title_selectors = [
                    "input[placeholder*='输入视频标题']",
                    "input.byte-input",
                    "input[maxlength='30']",
                ]
                for sel in title_selectors:
                    try:
                        loc = page.locator(sel).first
                        if await loc.is_visible():
                            title_input = loc
                            break
                    except Exception:
                        pass

                if title_input:
                    await title_input.click()
                    await page.keyboard.press("Meta+a")
                    await page.keyboard.press("Backspace")
                    # 今日头条视频标题通常限 30 字以内
                    await title_input.fill(title[:30])
                    await asyncio.sleep(0.5)

                # 录入简介 (ProseMirror)
                desc_input = None
                desc_selectors = [
                    "div.ProseMirror[contenteditable='true']",
                    "div[role='textbox']",
                ]
                for sel in desc_selectors:
                    try:
                        loc = page.locator(sel).first
                        if await loc.is_visible():
                            desc_input = loc
                            break
                    except Exception:
                        pass

                if desc_input:
                    await desc_input.click()
                    await page.keyboard.press("Meta+a")
                    await page.keyboard.press("Backspace")
                    await desc_input.press_sequentially(content[:400], delay=30)
                    await asyncio.sleep(1)

                await check_risk_verification(page, "简介录入")

                # 等待视频上传进度 100%
                print(json.dumps({
                    "status": "running",
                    "percent": 80,
                    "message": "表单填写完毕，正在等待视频在后台完全上传完毕..."
                }))
                sys.stdout.flush()

                upload_ready = False
                for _ in range(36): # 最大等待 6 分钟
                    await check_risk_verification(page, "视频上传等待")
                    page_text = await page.inner_text("body")
                    if any(kw in page_text for kw in ["上传成功", "上传完成", "完成", "重新上传"]):
                        upload_ready = True
                        break
                    await asyncio.sleep(10)

                if not upload_ready:
                    print(json.dumps({
                        "status": "running",
                        "percent": 85,
                        "message": "未检测到明确的上传成功标志，尝试直接发布..."
                    }))
                    sys.stdout.flush()

                # 点击发布
                publish_btn = None
                for sel in [
                    "button:has-text('发布')",
                    "button.byte-btn-primary",
                    "button.publish-content"
                ]:
                    try:
                        loc = page.locator(sel).first
                        if await loc.is_visible():
                            publish_btn = loc
                            break
                    except Exception:
                        pass

                if publish_btn:
                    await publish_btn.click()
                    await asyncio.sleep(6)
                else:
                    raise Exception("无法定位到今日头条视频投稿『发布』按钮")

            else:
                # ======================== 微头条图文流程 ========================
                target_url = "https://mp.toutiao.com/profile_v4/weitoutiao/publish"
                print(json.dumps({
                    "status": "running",
                    "percent": 40,
                    "message": f"已注入 Cookies，正在打开今日头条微头条发布页: {target_url}..."
                }))
                sys.stdout.flush()

                await page.goto(target_url, wait_until="domcontentloaded")
                await asyncio.sleep(5)
                await check_risk_verification(page, "打开微头条页面")

                if "login" in page.url:
                    raise Exception("登录校验失败：今日头条登录态已失效，请重新绑定账号。")

                print(json.dumps({
                    "status": "running",
                    "percent": 55,
                    "message": "已成功登录微头条页，正在录入博文..."
                }))
                sys.stdout.flush()

                await close_popups(page)

                # 定位编辑器
                editor = None
                editor_selectors = [
                    "div.ProseMirror[contenteditable='true']",
                    "div[role='textbox']",
                    "[class*='editor'] [contenteditable='true']"
                ]
                for sel in editor_selectors:
                    try:
                        loc = page.locator(sel).first
                        if await loc.is_visible():
                            editor = loc
                            break
                    except Exception:
                        pass

                if not editor:
                    raise Exception("无法定位到今日头条微头条编辑器输入框")

                await editor.click()
                await asyncio.sleep(0.5)
                await page.keyboard.press("Meta+a")
                await asyncio.sleep(0.2)
                await page.keyboard.press("Backspace")
                await editor.press_sequentially(full_text, delay=30)
                await asyncio.sleep(1.5)

                await check_risk_verification(page, "文案输入")

                # 上传图片
                if images:
                    print(json.dumps({
                        "status": "running",
                        "percent": 70,
                        "message": f"检测到图文素材，正在上传 {len(images[:9])} 张图片..."
                    }))
                    sys.stdout.flush()

                    # 按 Escape 键关闭可能弹出的话题气泡/下拉框
                    try:
                        await page.keyboard.press("Escape")
                        await asyncio.sleep(0.5)
                    except Exception:
                        pass

                    # 点击“图片”按钮以在 DOM 中加载 input[type="file"]
                    try:
                        image_btn = None
                        for sel_btn in ['span:text("图片")', '.image-upload-btn', 'div:text("图片")', '[class*="upload"]']:
                            try:
                                loc = page.locator(sel_btn).first
                                if await loc.is_visible():
                                    image_btn = loc
                                    break
                            except Exception:
                                pass
                        if image_btn:
                            print("点击『图片』上传按钮...")
                            await image_btn.click(force=True)
                            await asyncio.sleep(1.5)
                    except Exception as e_click:
                        print(f"点击图片按钮失败: {str(e_click)}")

                    await page.wait_for_selector('input[type="file"]', state="attached", timeout=10000)
                    file_input = page.locator('input[type="file"]').first

                    valid_images = [img for img in images[:9] if os.path.exists(img)]
                    if not valid_images:
                        raise FileNotFoundError("指定的微头条本地图片素材均不存在！")

                    await file_input.set_input_files(valid_images)
                    await asyncio.sleep(8)
                    await check_risk_verification(page, "图片上传")

                    # 点击上传抽屉中的“确定”按钮以完成插入
                    try:
                        confirm_btn = None
                        for confirm_sel in ['.byte-drawer-footer button:has-text("确定")', 'button:has-text("确定")', '.footer button:has-text("确定")', '.byte-drawer-footer button']:
                            try:
                                loc = page.locator(confirm_sel).last
                                if await loc.is_visible():
                                    confirm_btn = loc
                                    break
                            except Exception:
                                pass
                        if confirm_btn:
                            print("点击图文上传『确定』确认按钮...")
                            await confirm_btn.click()
                            await asyncio.sleep(2)
                    except Exception as e_confirm:
                        print(f"点击图片确定按钮失败: {str(e_confirm)}")

                # 点击发布微头条
                print(json.dumps({
                    "status": "running",
                    "percent": 88,
                    "message": "微头条素材准备完毕，正在点击发布..."
                }))
                sys.stdout.flush()

                publish_btn = None
                for sel in [
                    "button.publish-content",
                    "button:has-text('发布')",
                    "button.byte-btn-primary"
                ]:
                    try:
                        loc = page.locator(sel).first
                        if await loc.is_visible():
                            publish_btn = loc
                            break
                    except Exception:
                        pass

                if publish_btn:
                    await publish_btn.click()
                    print(json.dumps({
                        "status": "running",
                        "percent": 94,
                        "message": "已点击发布，正在同步状态..."
                    }))
                    sys.stdout.flush()
                    await asyncio.sleep(6)
                else:
                    raise Exception("无法定位到今日头条微头条『发布』按钮")

            await check_risk_verification(page, "发布后校验")

            # ======================== 提取发布结果 ========================
            publish_url = "https://mp.toutiao.com/profile_v4/weitoutiao/manage"
            post_id = f"toutiao_{int(time.time())}"

            try:
                # 跳转至内容管理列表触发作品 API 加载
                manage_url = "https://mp.toutiao.com/profile_v4/weitoutiao/manage"
                print(json.dumps({
                    "status": "running",
                    "percent": 95,
                    "message": "正在跳转至头条内容管理页面以获取最新作品 ID..."
                }))
                sys.stdout.flush()
                await page.goto(manage_url, wait_until="domcontentloaded")
                await asyncio.sleep(6)

                # 优先从接口拦截的 ID 数组中寻找最新的第一个
                create_ids = [m for url, m in captured_ids if "create" in url or "publish" in url]
                list_ids = [m for url, m in captured_ids if "list" in url or "content" in url or "manage" in url]

                aweme_id = None
                if create_ids:
                    aweme_id = create_ids[-1]
                    print(f"从创建接口获取到作品 ID: {aweme_id}")
                elif list_ids:
                    aweme_id = list_ids[0]
                    print(f"从管理列表获取到作品 ID: {aweme_id}")

                if aweme_id:
                    post_id = aweme_id
                    # 今日头条公开播放/阅读链接前缀通常是 toutiao.com/group/{id}/
                    publish_url = f"https://www.toutiao.com/group/{aweme_id}/"
                else:
                    # 兜底从 a 标签查找
                    links = await page.locator("a").all()
                    for link in links:
                        href = await link.get_attribute("href") or ""
                        match = re.search(r'group/(\d+)', href)
                        if match:
                            post_id = match.group(1)
                            publish_url = f"https://www.toutiao.com/group/{post_id}/"
                            print(f"从页面超链接中匹配到作品 ID: {post_id}")
                            break

                print(json.dumps({
                    "status": "running",
                    "percent": 98,
                    "message": f"成功获取发布作品链接: {publish_url}"
                }))
                sys.stdout.flush()

            except Exception as e_url:
                print(json.dumps({
                    "status": "running",
                    "percent": 97,
                    "message": f"无法捕获精确作品链接，使用后台链接作为兜底: {str(e_url)}"
                }))
                sys.stdout.flush()

        except Exception as e_inner:
            screenshot_path = "/Users/tommy/.gemini/antigravity/brain/5f5911c3-c1f9-4cb0-a3db-e0c26042f634/toutiao_debug_screenshot.png"
            try:
                await page.screenshot(path=screenshot_path)
                print(json.dumps({
                    "status": "running",
                    "percent": 99,
                    "message": "已保存运行错误截图至 toutiao_debug_screenshot.png"
                }))
                sys.stdout.flush()
            except Exception:
                pass
            raise e_inner

        # 成功输出
        print(json.dumps({
            "status": "success",
            "percent": 100,
            "message": "今日头条内容发布成功！",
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
        "message": f"今日头条自动发布运行失败: {str(e)}"
    }))
    sys.stdout.flush()
    sys.exit(1)
