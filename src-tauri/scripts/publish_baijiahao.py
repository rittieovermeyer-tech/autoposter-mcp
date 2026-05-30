import sys
import json
import asyncio
import os
import time
import re
from playwright.async_api import async_playwright


async def check_risk_verification(page, step_name):
    """检测并等待百家号安全风控/验证码弹窗完成（支持全 Frame 扫描）"""
    risk_selectors = [
        ".captcha-verify-container",
        ".verify-captcha-container",
        ".geetest_holder",
        "iframe[src*='captcha']",
        "iframe[src*='geetest']",
        "[class*='verify-modal']"
    ]
    risk_texts = ["请完成验证", "安全验证", "滑块验证", "验证码", "请通过安全验证", "滑动验证", "点击图片"]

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
            "message": f"【风控拦截】检测到百家号触发安全验证（触发源: {triggered_by}）。已拉起浏览器，请在弹出的窗口中手动完成验证（如拖动滑块或选择字符），系统将自动继续发布..."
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
    """自动关闭任何新手引导/提示弹窗/活动推广等"""
    pop_selectors = [
        ".cheetah-modal-close",
        ".close-icon",
        "button[aria-label='Close']",
        ".guide-close"
    ]
    for sel in pop_selectors:
        try:
            loc = page.locator(sel).first
            if await loc.is_visible():
                print(f"自动点击关闭新手引导/弹窗: {sel}")
                await loc.click(force=True, timeout=2000)
                await asyncio.sleep(0.5)
        except Exception:
            pass


def build_baijiahao_text(title, content, tags):
    """拼接百家号动态文案并截断至 1000 字"""
    full_text = ""
    if title.strip():
        full_text += f"【{title.strip()}】\n"
    full_text += content.strip()
    if tags:
        tag_text = " ".join([f"#{t.strip()}#" for t in tags if t.strip()])
        if tag_text:
            full_text += f"\n{tag_text}"
            
    if len(full_text) > 1000:
        full_text = full_text[:997] + "..."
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

    images = [f for f in media_files if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp'))]
    full_text = build_baijiahao_text(title, content, tags)

    print(json.dumps({
        "status": "running",
        "percent": 10,
        "message": f"内容解析完成。动态字数 {len(full_text)} 字。正在启动 Playwright 浏览器..."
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
        print("注入的 Cookie 名称:", [c["name"] for c in playwright_cookies])
        page = await context.new_page()

        # 监听控制台和页面错误
        page.on("console", lambda msg: print(f"[Browser Console] {msg.type}: {msg.text}"))
        page.on("pageerror", lambda err: print(f"[Browser PageError] {err}"))
        
        # 监听网络请求和响应
        page.on("request", lambda req: print(f"[Network Request] {req.method} {req.url}") if "baijiahao.baidu.com" in req.url else None)
        page.on("response", lambda res: print(f"[Network Response] {res.status} {res.url}") if "baijiahao.baidu.com" in res.url else None)

        # 注册网络拦截，捕获新发布的 id
        captured_ids = []

        async def handle_response(response):
            url = response.url
            if "baijiahao.baidu.com" in url and any(kw in url for kw in ["publish", "dynamic", "list", "content", "submit"]):
                try:
                    text = await response.text()
                    matches = re.findall(r'"(?:id|app_id|article_id|id_str)"\s*:\s*"?(\d+)"?', text)
                    for m in matches:
                        if len(m) >= 15:
                            captured_ids.append((url, m))
                except Exception:
                    pass

        page.on("response", handle_response)

        try:
            home_url = "https://baijiahao.baidu.com/"
            print(json.dumps({
                "status": "running",
                "percent": 35,
                "message": f"已注入 Cookies，正在打开百家号主页: {home_url}..."
            }))
            sys.stdout.flush()

            await page.goto(home_url, wait_until="domcontentloaded")
            await asyncio.sleep(6)
            await check_risk_verification(page, "打开主页")

            # 截图并打印主页元素
            await page.screenshot(path="/Users/tommy/.gemini/antigravity/brain/5f5911c3-c1f9-4cb0-a3db-e0c26042f634/home_debug.png")
            print("[调试] 主页 URL:", page.url)

            # 点击 "+ 发布作品" 按钮
            print("正在点击 '+ 发布作品' 按钮...")
            try:
                await page.get_by_text("发布作品").first.click(timeout=5000)
            except Exception as e_click:
                print("点击 '发布作品' 失败, 尝试点击 '+' 按钮:", str(e_click))
                await page.locator(".cheetah-btn-primary").first.click()

            # 等待默认编辑器渲染
            print("等待默认图文编辑器渲染...")
            await page.wait_for_selector("text=请输入标题", timeout=15000)

            # 打印当前所有 frames
            print(f"[调试] 当前 Frames 个数: {len(page.frames)}")
            for i, frame in enumerate(page.frames):
                print(f"[调试] Frame {i}: name='{frame.name}', url='{frame.url}'")
                try:
                    txt = await frame.locator("body").inner_text()
                    print(f"  Frame {i} body text first 150 chars: {txt[:150]}")
                except Exception as e_f:
                    print(f"  Frame {i} error: {str(e_f)}")

            # 查找并打印包含 '图文' 或 '动态' 的所有元素 HTML (在所有 frames 中查找)
            print("=== [调试] 开始在所有 Frames 中查找匹配文本的元素 ===")
            for f_idx, frame in enumerate(page.frames):
                print(f"--- Frame {f_idx} 搜索 ---")
                try:
                    locs = await frame.locator("text=图文").all()
                    for idx, loc in enumerate(locs):
                        tag = await loc.evaluate("el => el.tagName")
                        cl = await loc.evaluate("el => el.className")
                        html = await loc.evaluate("el => el.outerHTML")
                        print(f"Frame {f_idx} Match '图文' {idx}: tag={tag}, class='{cl}', html={html[:150]}")
                except Exception as e_match:
                    print(f"Frame {f_idx} Match '图文' error: {str(e_match)}")

                try:
                    locs_dyn = await frame.locator("text=动态").all()
                    for idx, loc in enumerate(locs_dyn):
                        tag = await loc.evaluate("el => el.tagName")
                        cl = await loc.evaluate("el => el.className")
                        html = await loc.evaluate("el => el.outerHTML")
                        print(f"Frame {f_idx} Match '动态' {idx}: tag={tag}, class='{cl}', html={html[:150]}")
                except Exception as e_match:
                    print(f"Frame {f_idx} Match '动态' error: {str(e_match)}")
            print("=== [调试] 匹配元素扫描结束 ===")

            # 点击 "动态" 选项卡
            print("正在尝试点击顶部的 '动态' 选项卡...")
            # 我们在所有 frame 中用 JS 寻找并点击 '动态' tab 元素（穿透 Shadow DOM）
            print("正在以 JS 穿透 Shadow DOM 寻找 '动态' Tab 元素...")
            js_click_script = """
            () => {
                function findElementByText(text, root = document) {
                    // 1. 检查当前 root 下匹配的选择器
                    let elements = root.querySelectorAll('div, span, li, a');
                    for (let el of elements) {
                        if (el.textContent.trim() === text) {
                            // 检查类名或 role
                            let cl = el.className || '';
                            let role = el.getAttribute('role') || '';
                            let html = el.outerHTML || '';
                            if (html.includes('tabs-tab') || cl.includes('tabs') || cl.includes('list-item') || role === 'tab') {
                                return el;
                            }
                        }
                    }
                    // 2. 递归查找 Shadow DOM
                    let all = root.querySelectorAll('*');
                    for (let el of all) {
                        if (el.shadowRoot) {
                            let found = findElementByText(text, el.shadowRoot);
                            if (found) return found;
                        }
                    }
                    return null;
                }

                let target = findElementByText('动态');
                if (target) {
                    console.log('JS 成功找到目标 Tab 元素:', target.tagName, target.className);
                    // 向上查找或直接点击
                    target.click();
                    return { found: true, tag: target.tagName, class: target.className };
                }
                return { found: false };
            }
            """
            
            js_res = await page.evaluate(js_click_script)
            print("[调试] JS 查找与点击结果:", js_res)

            # 稍等片刻让编辑器切换并初始化
            await asyncio.sleep(4)
            current_url = page.url

            current_url = page.url
            current_title = await page.title()
            print(f"[调试] 当前页面 URL: {current_url}, 标题: {current_title}")

            # 校验登录状态
            if "login" in current_url or "builder/rc/edit" not in current_url:
                raise Exception(f"登录校验失败：未处于编辑页。当前 URL: {current_url}")

            print(json.dumps({
                "status": "running",
                "percent": 55,
                "message": "已成功登录百家号，正在录入内容..."
            }))
            sys.stdout.flush()

            await close_popups(page)

            # 调试：打印所有 textarea 和输入框信息
            print("=== [调试] 开始扫描百家号页面输入框 ===")
            print("[调试] Page text content:", await page.locator("body").inner_text())
            print("[调试] Page HTML length:", len(await page.content()))
            print("[调试] Frames count:", len(page.frames))
            for i, frame in enumerate(page.frames):
                print(f"[调试] Frame {i}: name='{frame.name}', url='{frame.url}'")
                try:
                    f_text = await frame.locator("body").inner_text()
                    print(f"  Frame {i} body text first 200 chars: {f_text[:200]}")
                except Exception as e_f:
                    print(f"  Frame {i} error: {str(e_f)}")

            textareas = await page.locator("textarea").all()
            for idx, ta in enumerate(textareas):
                ph = await ta.get_attribute("placeholder") or ""
                cl = await ta.get_attribute("class") or ""
                vis = await ta.is_visible()
                print(f"[调试] Textarea {idx}: placeholder='{ph}', class='{cl}', visible={vis}")
            
            divs = await page.locator("div[contenteditable='true']").all()
            for idx, dv in enumerate(divs):
                cl = await dv.get_attribute("class") or ""
                vis = await dv.is_visible()
                ph = await dv.get_attribute("placeholder") or ""
                print(f"[调试] Editable Div {idx}: class='{cl}', visible={vis}, placeholder='{ph}'")
            print("=== [调试] 输入框扫描结束 ===")

            # 定位百家号动态输入框 (循环等待加载)
            editor = None
            editor_selectors = [
                "textarea[placeholder*='发布']",
                "textarea[placeholder*='动态']",
                "textarea[placeholder*='分享']",
                "div[contenteditable='true']",
                ".cheetah-textarea",
                ".cheetah-textarea textarea",
                ".editor-textarea",
                "textarea"
            ]
            
            print("正在循环等待编辑器输入框渲染...")
            for wait_sec in range(25):
                for sel in editor_selectors:
                    try:
                        loc = page.locator(sel).first
                        if await loc.is_visible():
                            editor = loc
                            print(f"成功定位到输入框, 选择器: {sel}, 等待了 {wait_sec} 秒")
                            break
                    except Exception:
                        pass
                if editor:
                    break
                await asyncio.sleep(1)

            if not editor:
                # 再次调试截图并保存
                await page.screenshot(path="/Users/tommy/.gemini/antigravity/brain/5f5911c3-c1f9-4cb0-a3db-e0c26042f634/baijiahao_debug_screenshot.png")
                raise Exception("无法定位到百家号动态编辑器输入框")

            await editor.click(force=True)
            await asyncio.sleep(0.5)
            # 清空输入框
            await page.keyboard.press("Meta+a")
            await asyncio.sleep(0.2)
            await page.keyboard.press("Backspace")
            
            # 输入内容
            if await editor.get_attribute("contenteditable") == "true":
                await editor.press_sequentially(full_text, delay=30)
            else:
                await editor.fill(full_text)
                
            await asyncio.sleep(1.5)
            await check_risk_verification(page, "文案录入")

            # 上传图片
            if images:
                print(json.dumps({
                    "status": "running",
                    "percent": 70,
                    "message": f"检测到图文素材，正在上传 {len(images[:9])} 张图片..."
                }))
                sys.stdout.flush()

                # 尝试定位并点击上传卡片 (加上 `empty` 或 `wrap` 的 class)
                try:
                    uploader_card = None
                    for sel_card in [
                        "div[class*='empty']",
                        "div[class*='wrap']",
                        ".FeEditorApp-_971503697980b5f9-wrap",
                        ".FeEditorApp-f24c07eef5b39d04-listWrap div"
                    ]:
                        try:
                            loc = page.locator(sel_card).first
                            if await loc.is_visible():
                                uploader_card = loc
                                break
                        except Exception:
                            pass
                    
                    if uploader_card:
                        print("找到上传卡片，正在点击以触发文件选择框...")
                        await uploader_card.click(force=True)
                        await asyncio.sleep(2.5)
                    else:
                        print("无法定位到上传卡片")
                except Exception as e_click:
                    print("点击上传卡片失败:", str(e_click))

                file_input = None
                try:
                    await page.wait_for_selector('input[type="file"]', state="attached", timeout=10000)
                    file_input = page.locator('input[type="file"]').first
                except Exception as e_timeout:
                    print("[调试] 点击卡片后 wait_for_selector input[type='file'] 仍失败, 开始扫描所有 input:")
                    try:
                        inputs = await page.locator("input").all()
                        for idx, ipt in enumerate(inputs):
                            tp = await ipt.get_attribute("type") or ""
                            cl = await ipt.get_attribute("class") or ""
                            print(f"Input {idx}: type='{tp}', class='{cl}'")
                    except Exception as e_scan:
                        print("扫描 inputs 失败:", str(e_scan))
                    raise e_timeout

                valid_images = [img for img in images[:9] if os.path.exists(img)]
                if not valid_images:
                    raise FileNotFoundError("指定的百家号本地图片素材均不存在！")

                await file_input.set_input_files(valid_images)
                await asyncio.sleep(8)
                await check_risk_verification(page, "图片上传")

            # 点击发布按钮
            print(json.dumps({
                "status": "running",
                "percent": 88,
                "message": "百家号动态素材就绪，正在点击发布..."
            }))
            sys.stdout.flush()

            publish_btn = None
            for sel in [
                "button:has-text('发布')",
                ".cheetah-btn-primary",
                "button.cheetah-btn"
            ]:
                try:
                    loc = page.locator(sel).first
                    if await loc.is_visible():
                        publish_btn = loc
                        break
                except Exception:
                    pass

            if publish_btn:
                # 等待按钮解除 disabled
                for _ in range(10):
                    disabled = await publish_btn.get_attribute("disabled")
                    if disabled is None:
                        break
                    await asyncio.sleep(1)

                await publish_btn.click(force=True)
                print(json.dumps({
                    "status": "running",
                    "percent": 94,
                    "message": "已点击发布，正在同步状态..."
                }))
                sys.stdout.flush()
                await asyncio.sleep(6)
            else:
                raise Exception("无法定位到百家号动态『发布』按钮")

            await check_risk_verification(page, "发布后校验")

            # ======================== 提取发布结果 ========================
            publish_url = "https://baijiahao.baidu.com/builder/rc/home"
            post_id = f"baijiahao_{int(time.time())}"

            try:
                # 跳转到内容列表页以触发作品列表加载
                manage_url = "https://baijiahao.baidu.com/builder/rc/home"
                await page.goto(manage_url, wait_until="domcontentloaded")
                await asyncio.sleep(5)

                # 优先从捕获的接口拦截 ID 中寻找最新的第一个
                create_ids = [m for url, m in captured_ids if "submit" in url or "publish" in url or "dynamic" in url]
                list_ids = [m for url, m in captured_ids if "list" in url or "content" in url]

                aweme_id = None
                if create_ids:
                    aweme_id = create_ids[-1]
                    print(f"从创建接口响应中提取到 ID: {aweme_id}")
                elif list_ids:
                    aweme_id = list_ids[0]
                    print(f"从列表接口响应中提取到 ID: {aweme_id}")

                if aweme_id:
                    post_id = aweme_id
                    publish_url = f"https://baijiahao.baidu.com/s?id={aweme_id}"
                else:
                    # 兜底匹配页面上的 s?id= 链接
                    links = await page.locator("a").all()
                    for link in links:
                        href = await link.get_attribute("href") or ""
                        match = re.search(r's\?id=(\d+)', href)
                        if match:
                            post_id = match.group(1)
                            publish_url = f"https://baijiahao.baidu.com/s?id={post_id}"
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
                    "message": f"无法捕获精确作品链接，使用后台主页兜底: {str(e_url)}"
                }))
                sys.stdout.flush()

        except Exception as e_inner:
            screenshot_path = "/Users/tommy/.gemini/antigravity/brain/5f5911c3-c1f9-4cb0-a3db-e0c26042f634/baijiahao_debug_screenshot.png"
            try:
                await page.screenshot(path=screenshot_path)
                print(json.dumps({
                    "status": "running",
                    "percent": 99,
                    "message": "已保存运行错误截图至 baijiahao_debug_screenshot.png"
                }))
                sys.stdout.flush()
            except Exception:
                pass
            raise e_inner

        # 成功输出
        print(json.dumps({
            "status": "success",
            "percent": 100,
            "message": "百家号动态发布成功！",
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
        "message": f"百家号自动发布运行失败: {str(e)}"
    }))
    sys.stdout.flush()
    sys.exit(1)
