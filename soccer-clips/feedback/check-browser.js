// Run with playwright-cli run-code --filename after opening the local page.
// Use a real browser so the checks include MP4 decoding, hash routing and
// keyboard defaults such as Enter activating the newly focused menu button.
async page => {
  const check = (ok, message) => { if (!ok) throw Error(message); };
  const button = name => page.getByRole("button", { name, exact: true });
  const read = id => page.locator("#" + id).textContent();
  await page.setViewportSize({width: 320, height: 710});
  await page.goto(page.url().split("#")[0] + "#shot");
  await page.reload();
  await page.getByRole("heading", {name: "Shot", exact: true}).waitFor({timeout: 4000});
  check(await page.locator(".brand").evaluate(el => el.clientHeight <= 34), "Mobile header wraps");
  await page.setViewportSize({width: 390, height: 844});
  await button("Browse animations").click();
  const search = page.getByRole("searchbox");
  await search.fill("clip 19");
  await search.press("Enter");
  await page.waitForURL(url => url.hash === "#dive-low", {timeout: 3000});
  check(!await page.locator("aside").isVisible(), "Enter must close the mobile library");
  await page.getByRole("heading", {name: "Low dive", exact: true}).waitFor();
  check((await read("family")).includes("Example 3"), "Wrong keeper example");
  await button("F43").click();
  check(await read("simFrame") === "F43", "Simulation citation did not seek");
  await page.keyboard.press("ArrowRight");
  check(await read("simFrame") === "F44", "Step failed");
  await page.keyboard.press("c");
  check(await read("simFrame") === "F43" && await read("filmFrame") === "F46", "Cue alignment");
  await button("Play").click();
  await page.waitForFunction(() => document.querySelector("video").currentTime > 1.65);
  await button("Pause").click();
  await button("Full frame").click();
  await button("Follow player").click();

  await page.setViewportSize({width: 1360, height: 900});
  await search.fill("not a movement");
  await button("Clear filters").click();
  await button("Partial").click();
  check(await read("total") === "23", "Partial matches");
  await button("New").click();
  check(await read("total") === "10", "New animations");
  await page.locator('nav a[href="#step-over"]').click();
  await page.waitForFunction(() => document.querySelector("#action").textContent.startsWith("05 ·"));
  check((await read("family")).includes("New"), "New movement with older footage");
  await button("Updated").click();
  check(await read("total") === "43", "Previously reviewed animations");
  await page.getByRole("link", {name: "Sole on the ball, Direct match"}).click();
  await page.getByRole("heading", {name: "Sole on the ball", exact: true}).waitFor({timeout: 4000});
  await page.waitForFunction(() => document.querySelector("video").readyState >= 2);
  check(await read("action") === "34 · Sole stop in close-up", "Wrong sole reference");
  check((await read("family")).includes("Updated"), "Missing revision marker");
  check(await read("simFrame") === "F42" && await read("filmFrame") === "F22", "Sole contact alignment");
  check(await page.locator("video").evaluate(v => v.currentSrc.endsWith("34_sole.mp4")), "Wrong film");
  check(await page.locator("#film a").count() === 1, "Missing sole-control demonstration");
  await button("All").click();
  // Check physical units independently of frame labels. These two figures
  // come from forward kinematics on the original 60 Hz Shot example.
  await page.getByRole("link", {name: "Shot, Direct match", exact: true}).click();
  await button("F116").click({timeout: 3000});
  check(await page.locator("#film a").count() === 0, "Previous action's demonstration still visible");
  await page.locator("#technical summary").click();
  await button("Pin F116").waitFor({timeout: 3000});
  const toes = page.getByRole("row", {name: /Left toe/});
  const values = await toes.locator("td").allTextContents();
  check(values[0] === "57" && values[1] === "30", "Shot toe heights " + values);
  await page.getByRole("link", {name: "Planted foot, Direct match"}).click();
  await button("F46").click({timeout: 3000});
  await button("Pin F46").click({timeout: 3000});
  await button("F51").click({timeout: 3000});
  const ankle = page.getByRole("row", {name: /Right ankle/});
  check((await ankle.locator("td").allTextContents())[2] === "37", "Planted ankle displacement");
  await page.locator("#events button").first().click();
  check(await read("simFrame") === "F43", "Strike event");
  await page.locator("#technical summary").click();
  const links = await page.locator("nav a").all();
  check(links.length === 64, "Missing animation");
  let videos = 0, jumps = 0;
  for (const link of links) {
    const name = await link.textContent();
    await link.click();
    await page.getByRole("heading", { name, exact: true, level: 1 }).waitFor({timeout: 4000});
    // File links must preserve the actual one-based example in Soccer Sim.
    // Served pages link to the source of that movement at the pinned revision.
    const target = new URL(await page.locator("#original").evaluate(a => a.href));
    if (page.url().startsWith("file:")) {
      const [, example] = (await read("family")).match(/Example (\d+)/);
      const hash = new URL(page.url()).hash + (example === "1" ? "" : "-" + example);
      check(target.pathname.endsWith("/soccer-sim/docs/animations/index.html") &&
        target.hash === hash, name + " original example");
    } else {
      check(target.pathname.includes("/soccer-sim/blob/c95329f") && /^#L\d+$/.test(target.hash),
        name + " source revision");
    }
    const paired = await page.locator("#footage").isVisible();
    const demo = page.locator("#film a");
    if (await demo.count()) {
      check(/^https:\/\//.test(await demo.getAttribute("href")), name + " demonstration URL");
      check(await demo.getAttribute("target") === "_blank", name + " replaces the viewer");
    }
    if (paired) {
      await page.waitForFunction(() => {
        const v = document.querySelector("video");
        return v.readyState >= 2 && !v.seeking;
      }, null, {timeout: 3500});
      const actual = await page.locator("video").evaluate(v => Math.floor(v.currentTime * 30));
      check(await read("filmFrame") === "F" + actual, name + " video frame");
      videos++;
    }
    for (const citation of await page.locator("article .jump").all()) {
      const frame = (await citation.textContent()).split("–")[0];
      const isFilm = await citation.evaluate(el => !!el.closest("#film"));
      await citation.click();
      check(await read(isFilm ? "filmFrame" : "simFrame") === frame, name + " jump " + frame);
      jumps++;
    }
    check(await page.locator("#error").isHidden(), name + " error");
    check(await page.evaluate(() => document.body.scrollWidth <= innerWidth), name + " overflow");
  }
  check(videos === links.length, "Missing video pair");
  return { animations: links.length, videos, jumps };
}
