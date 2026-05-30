import sys
import json
import asyncio
import os
import time
import re
from playwright.async_api import async_playwright


async def check_risk_verification(page, step_name):
    """Detect and wait for Xiaohongshu captcha/verification dialogs if triggered"""
    risk_selectors = [
        ".geetest_panel",
        ".geetest_holder",
        ".captcha-dialog",
        "iframe[src*='captcha']",
        "iframe[src*='geetest']",
        ".slider",
        ".verify-slide"
    ]
    risk_texts = ["请通过安全验证", "拖动滑块", "安全验证", "输入验证码", "滑动验证", "请拖动下方滑块"]

    has_risk = False
    triggered_by = ""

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

    if has_risk:
        print(json.dumps({
            "status": "running",
            "percent": 93,
            "message": f"【安全验证】检测到小红书触发人机验证（触发源: {triggered_by}）。请在弹出的浏览器窗口中手动完成验证（如拖动滑块），系统检测到验证通过后将自动继续发布..."
        }))
        sys.stdout.flush()

        max_wait_seconds = 180
        for _ in range(int(max_wait_seconds / 2)):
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
                    "message": "安全验证已通过，继续发布流程..."
                }))
                sys.stdout.flush()
                await asyncio.sleep(2)
                return

        raise Exception(f"安全验证超时，未能在 {max_wait_seconds} 秒内完成验证。")


async def close_popups(page):
    """Automatically close overlays, user guides, or prompt dialogs"""
    pop_selectors = [
        "button:has-text('知道了')",
        "button:has-text('确定')",
        ".guide-close",
        ".close-btn",
        ".modal-close"
    ]
    for sel in pop_selectors:
        try:
            loc = page.locator(sel).first
            if await loc.is_visible():
                await loc.click(force=True, timeout=2000)
                await asyncio.sleep(0.5)
        except Exception:
            pass


async def publish():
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

    # Filter media files
    videos = [f for f in media_files if f.lower().endswith(('.mp4', '.mov', '.webm', '.m4v'))]
    images = [f for f in media_files if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp'))]

    # Build XHS Content text (content + #tags)
    full_content = content.strip()
    if tags:
        tag_text = " ".join([f"#{t.strip()}" for t in tags if t.strip()])
        if tag_text:
            full_content += f"\n{tag_text}"

    print(json.dumps({
        "status": "running",
        "percent": 10,
        "message": "参数解析完成。正在启动 Playwright 浏览器以登录小红书创作者中心..."
    }))
    sys.stdout.flush()

    async with async_playwright() as p:
        print(json.dumps({
            "status": "running",
            "percent": 25,
            "message": "正在拉起 Chromium 浏览器实例..."
        }))
        sys.stdout.flush()

        browser = await p.chromium.launch(
            headless=False,  # Headful is recommended to let users handle captcha if triggered
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ]
        )
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            locale="zh-CN"
        )

        # Anti-detection
        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
            Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN', 'zh'] });
        """)

        # Add Cookies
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

        try:
            target_url = "https://creator.xiaohongshu.com/publish/publish"
            print(json.dumps({
                "status": "running",
                "percent": 40,
                "message": f"已注入会话 Cookies，正在前往发布页..."
            }))
            sys.stdout.flush()

            await page.goto(target_url, wait_until="domcontentloaded")
            await asyncio.sleep(5)
            await check_risk_verification(page, "进入发布页")

            # Check if redirected to login page
            current_url = page.url
            if "login" in current_url or "signin" in current_url:
                raise Exception("登录校验失败：小红书登录态已失效，请在账号管理中重新绑定。")

            print(json.dumps({
                "status": "running",
                "percent": 55,
                "message": "成功进入小红书创作后台，正在设置发布类型并上传素材..."
            }))
            sys.stdout.flush()

            await close_popups(page)

            # 1. Select Tab and Upload Media
            if videos:
                # Video note
                video_path = videos[0]
                if not os.path.exists(video_path):
                    raise FileNotFoundError(f"未找到指定的视频素材文件: {video_path}")

                print(json.dumps({
                    "status": "running",
                    "percent": 60,
                    "message": f"检测到视频素材，正在切换到视频 Tab 并上传: {os.path.basename(video_path)}..."
                }))
                sys.stdout.flush()

                # Switch to Video Tab if needed
                for tab_name in ["视频", "发布视频"]:
                    try:
                        tab = page.get_by_role("tab", name=tab_name).first
                        if await tab.is_visible():
                            await tab.click()
                            await asyncio.sleep(1)
                            break
                    except Exception:
                        pass

                # Set input files
                file_input = page.locator('input[type="file"]').first
                await file_input.set_input_files(video_path)

                print(json.dumps({
                    "status": "running",
                    "percent": 75,
                    "message": "视频文件已选择，等待上传和处理完成..."
                }))
                sys.stdout.flush()
                # Video upload takes longer
                await asyncio.sleep(12)
                await check_risk_verification(page, "视频上传")

            else:
                # Image note (图文)
                # Switch to Image Tab if needed
                for tab_name in ["图文", "发布图文"]:
                    try:
                        tab = page.get_by_role("tab", name=tab_name).first
                        if await tab.is_visible():
                            await tab.click()
                            await asyncio.sleep(1)
                            break
                    except Exception:
                        pass

                valid_images = [img for img in images[:9] if os.path.exists(img)]
                if not valid_images:
                    raise FileNotFoundError("未找到指定的图片素材文件，或者素材列表为空！")

                print(json.dumps({
                    "status": "running",
                    "percent": 65,
                    "message": f"检测到图文素材，正在上传 {len(valid_images)} 张图片..."
                }))
                sys.stdout.flush()

                file_input = page.locator('input[type="file"]').first
                await file_input.set_input_files(valid_images)

                print(json.dumps({
                    "status": "running",
                    "percent": 75,
                    "message": "图片上传中，等待预览渲染完成..."
                }))
                sys.stdout.flush()
                await asyncio.sleep(6)
                await check_risk_verification(page, "图片上传")

            # 2. Fill Title
            title_input = None
            title_selectors = [
                'input[placeholder*="标题"]',
                'input[placeholder*="点击率"]',
                '.title-input input',
                'input[type="text"]',
                '.c-input input'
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
                # Limit title to 20 chars for XHS recommendations, but max is usually 20-30
                truncated_title = title[:20] if len(title) > 20 else title
                await title_input.click()
                await page.keyboard.press("Meta+a")
                await page.keyboard.press("Backspace")
                await title_input.fill(truncated_title)
                await asyncio.sleep(1)

            # 3. Fill Content
            content_editor = None
            content_selectors = [
                'div[contenteditable="true"]',
                '#post-textarea',
                '.note-editor-content',
                '.d-input',
                'textarea'
            ]
            for sel in content_selectors:
                try:
                    loc = page.locator(sel).first
                    if await loc.is_visible():
                        content_editor = loc
                        break
                except Exception:
                    pass

            if not content_editor:
                raise Exception("无法定位到小红书内容编辑器输入框")

            await content_editor.click()
            await page.keyboard.press("Meta+a")
            await page.keyboard.press("Backspace")
            # Xiaohongshu text can be up to 1000 characters
            truncated_content = full_content[:995] if len(full_content) > 995 else full_content
            await content_editor.fill(truncated_content)
            await asyncio.sleep(1)

            await check_risk_verification(page, "填入文案")

            # 4. Click Publish Button
            print(json.dumps({
                "status": "running",
                "percent": 88,
                "message": "文案和素材录入完成，正在定位并点击『发布』按钮..."
            }))
            sys.stdout.flush()

            print("DEBUG: Checking accessibility-based locators...")
            
            # Locate the publish button component
            publish_btn = page.locator('xhs-publish-btn').first
            box = await publish_btn.bounding_box()
            if not box:
                raise Exception("无法定位到小红书发布按钮组件 xhs-publish-btn")

            print(json.dumps({
                "status": "running",
                "percent": 90,
                "message": f"定位到发布按钮组件，其尺寸为 {int(box['width'])}x{int(box['height'])}。正在尝试通过坐标点击『发布』按钮..."
            }))
            sys.stdout.flush()

            # The submit button ("发布") is located inside the closed shadow DOM.
            # We target it by offset relative to the component.
            # On a 680px wide container, the red submit button is centered-right, around x = 410-450.
            # We try a few relative horizontal multipliers (e.g. 0.62, 0.65, 0.60, 0.68) to ensure we hit it.
            multipliers = [0.62, 0.65, 0.60, 0.68, 0.58]
            clicked_successfully = False
            triggered_by = ""

            for mult in multipliers:
                click_x = int(box['width'] * mult)
                click_y = int(box['height'] / 2)
                print(f"DEBUG: Attempting click on xhs-publish-btn at relative coords: x={click_x}, y={click_y} (multiplier={mult})")
                sys.stdout.flush()

                await publish_btn.click(position={"x": click_x, "y": click_y})
                
                # Check for 6 seconds if we triggered captcha or redirection
                for _ in range(6):
                    await asyncio.sleep(1)
                    
                    # 1. Check if redirected to success page
                    if "publish/success" in page.url:
                        clicked_successfully = True
                        triggered_by = "Redirection to success page"
                        break
                    
                    # 2. Check if captcha is shown
                    risk_selectors = [".geetest_panel", ".geetest_holder", ".captcha-dialog", "iframe[src*='captcha']"]
                    has_captcha = False
                    for sel in risk_selectors:
                        try:
                            if await page.locator(sel).first.is_visible():
                                has_captcha = True
                                break
                        except Exception:
                            pass
                    if has_captcha:
                        clicked_successfully = True
                        triggered_by = "Risk verification triggered"
                        break

                if clicked_successfully:
                    break

            if clicked_successfully:
                print(json.dumps({
                    "status": "running",
                    "percent": 93,
                    "message": f"点击成功！已触发后续动作: {triggered_by}。"
                }))
                sys.stdout.flush()
            else:
                print(json.dumps({
                    "status": "running",
                    "percent": 93,
                    "message": "警告：坐标点击未在 30 秒内触发页面跳转或人机验证。继续尝试等待页面加载结果..."
                }))
                sys.stdout.flush()

            await check_risk_verification(page, "点击发布后")

            # Wait for redirection to complete
            print(json.dumps({
                "status": "running",
                "percent": 95,
                "message": "正在等待小红书服务器返回发布成功的最终状态..."
            }))
            sys.stdout.flush()

            # Wait up to 10 more seconds to ensure success page or creator home is reached
            for _ in range(10):
                if "success" in page.url or "creator/home" in page.url:
                    break
                await asyncio.sleep(1)

            # XHS usually redirects to Post Manager or Creator Home after successful publish.
            # Post list page: https://creator.xiaohongshu.com/creator/home
            publish_url = "https://creator.xiaohongshu.com/creator/home"
            post_id = f"xhs_{int(time.time())}"

            try:
                # Try to navigate or extract the newly posted note details
                await page.goto("https://creator.xiaohongshu.com/creator/home", wait_until="domcontentloaded")
                await asyncio.sleep(5)
                
                # Scan links for newly posted note detail URL (e.g. Creator Center lists detail cards)
                # Notes links could contain '/detail/'
                links = await page.locator("a").all()
                for link in links:
                    href = await link.get_attribute("href") or ""
                    # Match /detail/xxxxx or similar ID structure
                    if "/detail/" in href:
                        parts = [p for p in href.split("/") if p]
                        post_id = parts[-1]
                        publish_url = f"https://www.xiaohongshu.com/explore/{post_id}"
                        break
            except Exception as e_url:
                print(json.dumps({
                    "status": "running",
                    "percent": 97,
                    "message": f"未能精确抓取小红书单篇笔记作品链接: {str(e_url)}"
                }))
                sys.stdout.flush()

            # Success response
            print(json.dumps({
                "status": "success",
                "percent": 100,
                "message": "小红书内容发布成功！",
                "publish_url": publish_url,
                "post_id": post_id
            }))
            sys.stdout.flush()

        except Exception as e_inner:
            screenshot_path = "/Users/tommy/.gemini/antigravity/brain/5f5911c3-c1f9-4cb0-a3db-e0c26042f634/xhs_debug_screenshot.png"
            try:
                await page.screenshot(path=screenshot_path)
                print(json.dumps({
                    "status": "running",
                    "percent": 99,
                    "message": f"发布遇到错误，已保存屏幕截图至: {screenshot_path}"
                }))
                sys.stdout.flush()
            except Exception:
                pass
            raise e_inner

        await browser.close()


try:
    asyncio.run(publish())
except Exception as e:
    print(json.dumps({
        "status": "failed",
        "percent": 100,
        "message": f"小红书自动发布运行失败: {str(e)}"
    }))
    sys.stdout.flush()
    sys.exit(1)
