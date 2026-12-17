// Check in for the signed-in employee. The button opens the front camera.
// One selfie is required. There is no face matching.
(function () {
	const BLUR_MIN = 300;
	const DARK_MIN = 40;
	const HOT_LEVEL = 245;
	const HOT_SHARE = 0.3;
	const MSG_BLUR = "This photo is blurry. Hold the phone still and take it again.";
	const MSG_DARK = "This photo is too dark. Face the light and take it again.";
	const MSG_BRIGHT = "This photo is too bright. Move out of the glare and take it again.";

	function esc(value) {
		if (window.frappe && frappe.utils && frappe.utils.escape_html) return frappe.utils.escape_html(value == null ? "" : String(value));
		return String(value == null ? "" : value);
	}

	function isField(kind) {
		return kind === "Field sales" || kind === "Van";
	}

	function pinMissing(site) {
		if (!site) return true;
		return site.latitude == null || site.longitude == null || site.latitude === "" || site.longitude === "";
	}

	function blockMessage(me) {
		if (!me || !me.employee) return __("Your user is not linked to an Employee. Ask AJ.");
		return "";
	}

	function measure(source) {
		const preview = document.createElement("canvas");
		const longest = Math.max(source.width, source.height);
		const scale = longest > 160 ? 160 / longest : 1;
		preview.width = Math.max(3, Math.round(source.width * scale));
		preview.height = Math.max(3, Math.round(source.height * scale));
		const ctx = preview.getContext("2d");
		ctx.drawImage(source, 0, 0, preview.width, preview.height);
		const data = ctx.getImageData(0, 0, preview.width, preview.height).data;
		const width = preview.width;
		const height = preview.height;
		const gray = new Uint8Array(width * height);
		let total = 0;
		let hot = 0;
		for (let index = 0; index < gray.length; index++) {
			const offset = index * 4;
			const value = Math.round(0.299 * data[offset] + 0.587 * data[offset + 1] + 0.114 * data[offset + 2]);
			gray[index] = value;
			total += value;
			if (value >= HOT_LEVEL) hot += 1;
		}
		let acc = 0;
		let acc2 = 0;
		let seen = 0;
		for (let y = 1; y < height - 1; y++) {
			for (let x = 1; x < width - 1; x++) {
				const index = y * width + x;
				const value = gray[index - width] + gray[index - 1] + gray[index + 1] + gray[index + width] - 4 * gray[index];
				acc += value;
				acc2 += value * value;
				seen += 1;
			}
		}
		const meanEdge = acc / seen;
		const sharpness = acc2 / seen - meanEdge * meanEdge;
		const brightness = total / gray.length;
		if (brightness < DARK_MIN) return __(MSG_DARK);
		if (hot / gray.length >= HOT_SHARE) return __(MSG_BRIGHT);
		if (sharpness < BLUR_MIN) return __(MSG_BLUR);
		return "";
	}

	function mount(parent) {
		// Check in passes page.main, a jQuery object. Team passes a DOM node.
		if (parent && typeof parent.appendChild !== "function") parent = parent[0];
		if (!parent || typeof parent.appendChild !== "function") return;
		ensureStyle();
		const root = document.createElement("section");
		root.className = "check-day";
		parent.appendChild(root);
		const state = { me: null, place: "", stream: null, notice: "", fix: null, reference: null };

		root.addEventListener("click", (event) => {
			const action = event.target.closest("[data-act]");
			if (!action) return;
			if (action.dataset.act === "punch") beginPunch();
			if (action.dataset.act === "snap") takePhoto();
			if (action.dataset.act === "propose") proposePin();
		});
		root.addEventListener("change", (event) => {
			if (event.target.classList.contains("check-place")) state.place = event.target.value || "";
		});

		function load() {
			frappe.call({
				method: "melliflous_branding.team_records.my_attendance",
				callback(response) {
					state.me = (response && response.message) || {};
					state.reference = null;
					draw();
				},
			});
		}

		function draw() {
			const me = state.me || {};
			const blocked = blockMessage(me);
			const field = isField(me.staff_kind);
			const site = me.work_location || {};
			const status = !me.employee
				? ""
				: me.pending
					? __("Pending approval")
					: me.open_in
						? __("Checked in")
						: __("Not checked in");
			const where = !me.employee
				? ""
				: field
					? '<label>' + esc(__("Shop or market")) + '<select class="check-place"><option value="">' +
						esc(__("Choose")) + "</option>" +
						(me.places || []).map((place) => '<option value="' + esc(place.name) + '">' + esc(place.place_name) + "</option>").join("") +
						"</select></label>" +
						'<button type="button" data-act="propose">' + esc(__("Propose a new pin")) + "</button>"
					: "<p>" + esc(site.location_name || __("No site assigned")) + "</p>";
			const label = state.stream ? __("Take selfie") : me.open_in ? __("Check out") : __("Check in");
			const act = state.stream ? "snap" : "punch";
			root.innerHTML =
				"<h2>" + esc(__("Today")) + "</h2>" +
				(me.employee
					? "<p><strong>" + esc(me.employee_name) + "</strong> · " + esc(me.staff_kind || __("Staff type not set")) +
						(status ? " · " + esc(status) : "") + "</p>"
					: "") +
				(blocked ? "<p class=\"check-warn\">" + esc(blocked) + "</p>" : "") +
				"<p class=\"check-notice check-warn\"" + (state.notice ? "" : " hidden") + ">" + esc(state.notice || "") + "</p>" +
				where +
				'<div class="check-stage">' +
				'<video class="check-video" playsinline autoplay muted hidden></video>' +
				'<div class="check-oval" hidden></div></div>' +
				'<canvas class="check-frame" hidden></canvas>' +
				(state.stream ? "<p>" + esc(__("Look at the camera, then take the selfie.")) + "</p>" : "") +
				(me.employee && !blocked
					? '<button type="button" class="check-go" data-act="' + act + '">' + esc(label) + "</button>"
					: "");
			const select = root.querySelector(".check-place");
			if (select) select.value = state.place || "";
			const video = root.querySelector(".check-video");
			const oval = root.querySelector(".check-oval");
			if (state.stream && video) {
				video.hidden = false;
				video.srcObject = state.stream;
				if (oval) oval.hidden = false;
			}
		}

		function beginPunch() {
			const me = state.me || {};
			const blocked = blockMessage(me);
			if (blocked) {
				frappe.msgprint(blocked);
				return;
			}
			if (me.pending) {
				frappe.msgprint(__("Pending approval"));
				return;
			}
			if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !navigator.geolocation) {
				frappe.msgprint(__("This browser needs a camera and location."));
				return;
			}
			state.notice = "";
			state.fix = new Promise((resolve, reject) => {
				navigator.geolocation.getCurrentPosition(resolve, reject, { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 });
			});
			const camera = navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: false });
			camera
				.then((stream) => {
					stopStream();
					state.stream = stream;
					draw();
				})
				.catch(() => frappe.msgprint(__("Allow the camera and location, then try again.")));
		}

		function setNotice(text) {
			state.notice = text || "";
			const node = root.querySelector(".check-notice");
			if (!node) {
				draw();
				return;
			}
			node.hidden = !state.notice;
			node.textContent = state.notice;
		}

		function grab(video, canvas) {
			canvas.width = video.videoWidth;
			canvas.height = video.videoHeight;
			canvas.getContext("2d").drawImage(video, 0, 0);
			const copy = document.createElement("canvas");
			copy.width = canvas.width;
			copy.height = canvas.height;
			copy.getContext("2d").drawImage(canvas, 0, 0);
			return copy;
		}

		async function takePhoto() {
			if (state.capturing) return;
			const video = root.querySelector(".check-video");
			const canvas = root.querySelector(".check-frame");
			if (!video || !canvas || !video.videoWidth) {
				setNotice(__("Wait until the camera picture appears, then take the selfie."));
				return;
			}
			const frame = grab(video, canvas);
			const quality = measure(frame);
			if (quality) {
				setNotice(quality);
				return;
			}
			state.capturing = true;
			let position = null;
			try {
				position = await state.fix;
			} catch (error) {
				position = null;
			}
			state.capturing = false;
			const coords = position && position.coords;
			const gpsMissing = !coords || !coords.latitude || !coords.longitude || !coords.accuracy;
			frappe.call({
				method: "melliflous_branding.team_records.punch",
				args: {
					log_type: state.me && state.me.open_in ? "OUT" : "IN",
					latitude: gpsMissing ? 0 : coords.latitude,
					longitude: gpsMissing ? 0 : coords.longitude,
					accuracy: gpsMissing ? 0 : coords.accuracy,
					photo: frame.toDataURL("image/jpeg", 0.92),
					place_pin: state.place || "",
				},
				callback(response) {
					const row = (response && response.message) || {};
					stopStream();
					state.notice = "";
					if (row.status === "Pending Approval") {
						const reason = row.hold_reason || "";
						const message = reason.indexOf("GPS failed") !== -1
							? __("GPS failed. This check-in is waiting for approval.")
							: __("Pending approval");
						frappe.show_alert({ message: message, indicator: "orange" });
					}
					load();
				},
			});
		}

		function stopStream() {
			if (!state.stream) return;
			state.stream.getTracks().forEach((track) => track.stop());
			state.stream = null;
		}

		function proposePin() {
			if (!navigator.geolocation) {
				frappe.msgprint(__("This browser has no location."));
				return;
			}
			navigator.geolocation.getCurrentPosition(
				(position) => {
					const place_name = window.prompt(__("Shop or market name"));
					if (!place_name) return;
					frappe.call({
						method: "melliflous_branding.team_records.propose_place",
						args: {
							place_name: place_name,
							latitude: position.coords.latitude,
							longitude: position.coords.longitude,
							accuracy: position.coords.accuracy,
						},
						callback() {
							frappe.msgprint(__("Saved. AJ has to approve it before you can check in there."));
						},
					});
				},
				() => frappe.msgprint(__("Turn on location and try again.")),
				{ enableHighAccuracy: true, timeout: 20000, maximumAge: 0 }
			);
		}

		load();
	}

	function ensureStyle() {
		if (document.getElementById("check-day-style")) return;
		const style = document.createElement("style");
		style.id = "check-day-style";
		style.textContent =
			".check-day{display:flex;flex-direction:column;gap:10px;margin:0 0 18px;max-width:480px}" +
			".check-day button,.check-day select{min-height:44px;font-size:16px}" +
			".check-go{font-weight:700;background:#1c1917;color:#fff;border:0;border-radius:12px}" +
			".check-stage{position:relative;overflow:hidden;border-radius:12px}" +
			".check-video{width:100%;background:#111;border-radius:12px;min-height:220px}" +
			".check-oval{position:absolute;left:18%;right:18%;top:8%;bottom:8%;border:3px solid rgba(255,255,255,.9);border-radius:50%;box-shadow:0 0 0 999px rgba(0,0,0,.28);pointer-events:none}" +
			".check-warn{color:#b45309}";
		document.head.appendChild(style);
	}

	window.melliflousMountAttendance = mount;
})();
