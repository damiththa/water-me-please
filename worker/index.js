function timingSafeEqual(a, b) {
  const encoder = new TextEncoder();
  const aBytes = encoder.encode(a);
  const bBytes = encoder.encode(b);
  if (aBytes.length !== bBytes.length) {
    return false;
  }
  let diff = 0;
  for (let i = 0; i < aBytes.length; i++) {
    diff |= aBytes[i] ^ bBytes[i];
  }
  return diff === 0;
}

async function sendVoiceMonkeyAnnouncement(env, speechText) {
  if (!env.VOICEMONKEY_TOKEN || !env.VOICEMONKEY_DEVICE) {
    console.warn("VoiceMonkey token or device not configured.");
    return { configured: false };
  }
  try {
    const res = await fetch("https://api-v3.voicemonkey.io/announce", {
      method: "POST",
      headers: {
        "Authorization": `Bearer ${env.VOICEMONKEY_TOKEN}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        token: env.VOICEMONKEY_TOKEN,
        device: env.VOICEMONKEY_DEVICE,
        speech: speechText,
      }),
    });
    return { configured: true, status: res.status, ok: res.ok };
  } catch (err) {
    console.error(`VoiceMonkey fetch error: ${err.message}`);
    return { configured: true, error: err.message };
  }
}

export default {
  async fetch(request, env) {
    if (request.method !== "POST") {
      return new Response("Method Not Allowed. Send POST.", {
        status: 405,
        headers: { "Allow": "POST" },
      });
    }

    const expectedSecret = (env.FLIC_WEBHOOK_SECRET || "").trim();
    if (!expectedSecret) {
      console.error("FLIC_WEBHOOK_SECRET is not configured on this worker.");
      return new Response(
        JSON.stringify({ error: "Server misconfigured: missing webhook secret" }),
        {
          status: 500,
          headers: { "Content-Type": "application/json" },
        }
      );
    }

    const url = new URL(request.url);
    const providedSecret = (
      request.headers.get("X-Flic-Secret") ||
      url.searchParams.get("key") ||
      ""
    ).trim();

    if (!providedSecret || !timingSafeEqual(providedSecret, expectedSecret)) {
      console.warn("Unauthorized request rejected.");
      return new Response(
        JSON.stringify({ error: "Unauthorized" }),
        {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }
      );
    }

    try {
      const trmnlKey = (env.TRMNL_DEVICE_API_KEY || "").trim();
      const pluginId = (env.TRMNL_PLUGIN_ID || "").trim();
      const eventType = env.EVENT_TYPE || "flic_water_all_dev";

      console.log(`Processing Flic trigger for event: ${eventType}`);

      // 1. Query TRMNL current display API (Checks active screen in ~100ms)
      let filename = "";
      let allIdentifiers = "";
      if (trmnlKey) {
        try {
          const trmnlRes = await fetch("https://trmnl.com/api/display/current", {
            headers: { "access-token": trmnlKey },
          });

          if (trmnlRes.ok) {
            const data = await trmnlRes.json();
            filename = (data.filename || data.image_name || "").toLowerCase();
            const imageUrl = (data.image_url || "").toLowerCase();
            const pluginUuid = (data.plugin_uuid || "").toLowerCase();
            allIdentifiers = `${filename} ${imageUrl} ${pluginUuid}`;
            console.log(`Active TRMNL screen: ${filename}`);
          } else {
            console.warn(`Could not fetch TRMNL screen state: HTTP ${trmnlRes.status}`);
          }
        } catch (trmnlErr) {
          console.error(`Error querying TRMNL API: ${trmnlErr.message}`);
        }
      }

      // 2. Verify screen context
      let isMatch = false;
      if (!trmnlKey) {
        isMatch = true;
      } else if (pluginId) {
        isMatch = allIdentifiers.includes(pluginId.toLowerCase());
      } else {
        isMatch =
          allIdentifiers.includes("plugin-") ||
          allIdentifiers.includes("custom-") ||
          allIdentifiers.includes("water");
      }

      if (!isMatch) {
        console.log(`Screen check failed. Active screen '${filename}' did not match plugin ID '${pluginId}'.`);

        // Announce immediately via VoiceMonkey with Bearer authorization and abort!
        const vmResult = await sendVoiceMonkeyAnnouncement(
          env,
          "Oops! Looks like the plant dashboard isn't on your screen. Try it when it is ON"
        );

        return new Response(
          JSON.stringify({
            status: "ignored",
            reason: "wrong_screen",
            active_screen: filename,
            expected_plugin: pluginId,
            voicemonkey: vmResult,
          }),
          {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }
        );
      }

      // 3. SCREEN VERIFIED!
      console.log("Screen context verified successfully.");

      // A. Instant VoiceMonkey confirmation (<1 second) with Bearer authorization
      const vmResult = await sendVoiceMonkeyAnnouncement(
        env,
        "Working on watering your plants now, this might take a bit of time"
      );

      // B. Dispatch GitHub Actions to perform Airtable updates & TRMNL refresh
      const ghRepo = env.GITHUB_REPO || "damiththa/water-me-please";
      const ghRes = await fetch(`https://api.github.com/repos/${ghRepo}/dispatches`, {
        method: "POST",
        headers: {
          "Authorization": `Bearer ${env.GITHUB_PAT}`,
          "Accept": "application/vnd.github+json",
          "User-Agent": "Cloudflare-Worker-Flic-Proxy",
        },
        body: JSON.stringify({
          event_type: eventType,
          client_payload: { screen_verified: true },
        }),
      });

      console.log(`GitHub Action dispatch status: ${ghRes.status}`);

      if (!ghRes.ok) {
        return new Response(
          JSON.stringify({
            status: "dispatch_failed",
            event_type: eventType,
            github_dispatch_status: ghRes.status,
            voicemonkey: vmResult,
          }),
          {
            status: 502,
            headers: { "Content-Type": "application/json" },
          }
        );
      }

      return new Response(
        JSON.stringify({
          status: "dispatched",
          event_type: eventType,
          github_dispatch_status: ghRes.status,
          voicemonkey: vmResult,
        }),
        {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }
      );
    } catch (err) {
      console.error(`Worker error: ${err.message}`);
      return new Response(
        JSON.stringify({ error: err.message }),
        {
          status: 500,
          headers: { "Content-Type": "application/json" },
        }
      );
    }
  },
};
