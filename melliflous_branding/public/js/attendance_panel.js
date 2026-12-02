// Check in for the signed-in employee. Camera and location start only on the button tap.
// The same clarity limits as photo_check.py. Face identity uses the bundled face-api weights.
(function () {
	const BLUR_MIN = 300;
	const DARK_MIN = 40;
	const HOT_LEVEL = 245;
	const HOT_SHARE = 0.3;
	const MATCH_MAX = 0.6;
	const COUNTDOWN_MS = 3000;
	const STEADY_MS = 1800;
	const SAMPLE_MS = 300;
	const FACE_ASSET = "20261201d";
	const MSG_BLUR = "This photo is blurry. Hold the phone still and take it again.";
	const MSG_DARK = "This photo is too dark. Face the light and take it again.";
	const MSG_BRIGHT = "This photo is too bright. Move out of the glare and take it again.";
	const MSG_NONE = "No face in this photo. Put your face in the oval and take it again.";
	const MSG_MANY = "More than one face in this photo. Only you should be in the frame. Take it again.";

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
		if (!me.staff_kind) return __("Ask AJ to set your staff type.");
		if (!isField(me.staff_kind)) {
			const site = me.work_location || {};
			if (!site.location_name && !site.name) return __("No site is assigned. Ask admin to set your work location.");
			if (pinMissing(site)) {
				return __("Your assigned site {0} has no location pin yet. Ask admin to add it.").replace("{0}", site.location_name || site.name);
			}
		}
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

	let modelsPromise = null;

	function ensureModels() {
		if (window.faceapi && window.faceapi.nets && window.faceapi.nets.tinyFaceDetector.params) return Promise.resolve(window.faceapi);
		if (modelsPromise) return modelsPromise;
		const base = "/assets/melliflous_branding/face/models";
		modelsPromise = new Promise((resolve, reject) => {
			const script = document.createElement("script");
			script.src = "/assets/melliflous_branding/face/face-api.min.js?v=" + FACE_ASSET;
			script.onload = () => resolve(window.faceapi);
			script.onerror = () => reject(new Error("face"));
			document.head.appendChild(script);
		})
			.then((api) =>
				Promise.all([
					api.nets.tinyFaceDetector.loadFromUri(base),
					api.nets.faceLandmark68Net.loadFromUri(base),
					api.nets.faceRecognitionNet.loadFromUri(base),
				]).then(() => api)
			)
			.catch(() => null);
		return modelsPromise;
	}

	function mount(parent) {
		if (!parent) return;
		ensureStyle();
		ensureModels();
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
			const label = state.stream ? __("Take photo") : me.open_in ? __("Check out") : __("Check in");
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
				(state.stream ? "<p>" + esc(__("Put your face in the oval, then take the photo.")) + "</p>" : "") +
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
			if (isField(me.staff_kind) && !state.place) {
				frappe.msgprint(__("Choose the shop or market you are at."));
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

		function faceInOval(box, width, height) {
			const cx = (box.x + box.width / 2) / width;
			const cy = (box.y + box.height / 2) / height;
			const across = (cx - 0.5) / 0.32;
			const down = (cy - 0.5) / 0.42;
			return across * across + down * down <= 1;
		}

		function shifted(previous, box, width) {
			if (!previous) return false;
			const dx = previous.x + previous.width / 2 - (box.x + box.width / 2);
			const dy = previous.y + previous.height / 2 - (box.y + box.height / 2);
			return Math.hypot(dx, dy) > width * 0.04;
		}

		function edgeScore(source) {
			const preview = document.createElement("canvas");
			const longest = Math.max(source.width, source.height);
			const scale = longest > 160 ? 160 / longest : 1;
			preview.width = Math.max(3, Math.round(source.width * scale));
			preview.height = Math.max(3, Math.round(source.height * scale));
			const ctx = preview.getContext("2d");
			ctx.drawImage(source, 0, 0, preview.width, preview.height);
			const data = ctx.getImageData(0, 0, preview.width, preview.height).data;
			const w = preview.width;
			const h = preview.height;
			let acc = 0;
			let acc2 = 0;
			let seen = 0;
			for (let y = 1; y < h - 1; y++) {
				for (let x = 1; x < w - 1; x++) {
					const index = (y * w + x) * 4;
					const value = data[index] * 4 - data[index - w * 4] - data[index - 4] - data[index + 4] - data[index + w * 4];
					acc += value;
					acc2 += value * value;
					seen += 1;
				}
			}
			if (!seen) return 0;
			const mean = acc / seen;
			return acc2 / seen - mean * mean;
		}

		async function takePhoto() {
			if (state.capturing) return;
			const video = root.querySelector(".check-video");
			const canvas = root.querySelector(".check-frame");
			if (!video || !canvas || !video.videoWidth) {
				setNotice(__("Hold still until the camera picture appears, then take the photo."));
				return;
			}
			const api = await ensureModels();
			if (!api) {
				setNotice(__("Hold still. The face check did not start. Refresh and try again."));
				return;
			}
			state.capturing = true;
			const started = performance.now();
			const options = new api.TinyFaceDetectorOptions({ inputSize: 224, scoreThreshold: 0.5 });
			let steady = 0;
			let previous = null;
			let tick = started;
			const kept = [];
			const finish = started + COUNTDOWN_MS;
			while (performance.now() < finish) {
				const left = Math.max(1, Math.ceil((finish - performance.now()) / 1000));
				setNotice(left + "  " + __("Hold still..."));
				const frame = grab(video, canvas);
				const found = await api.detectAllFaces(frame, options);
				const box = found.length === 1 ? found[0].box : null;
				const now = performance.now();
				const step = now - tick;
				tick = now;
				if (!box || !faceInOval(box, frame.width, frame.height) || shifted(previous, box, frame.width)) {
					steady = 0;
					setNotice(__("Hold still... Put your face in the oval."));
				} else {
					steady += step;
					if (!measure(frame) && Math.max(frame.width, frame.height) >= 480) {
						kept.push({ frame: frame, sharpness: edgeScore(frame) });
					}
				}
				previous = box;
				await new Promise((resolve) => window.setTimeout(resolve, SAMPLE_MS));
			}
			state.capturing = false;
			const duration = Math.round((performance.now() - started) / 100) / 10;
			if (steady < STEADY_MS || !kept.length) {
				setNotice(__("Hold still... The face moved. Take the photo again."));
				return;
			}
			kept.sort((a, b) => b.sharpness - a.sharpness);
			const best = kept[0].frame;
			const face = await readFace(best);
			if (face.error) {
				setNotice(face.error);
				return;
			}
			let position = null;
			try {
				position = await state.fix;
			} catch (error) {
				position = null;
			}
			const coords = position && position.coords;
			const gpsMissing = !coords || !coords.latitude || !coords.longitude || !coords.accuracy;
			frappe.call({
				method: "melliflous_branding.team_records.punch",
				args: {
					log_type: state.me && state.me.open_in ? "OUT" : "IN",
					latitude: gpsMissing ? 0 : coords.latitude,
					longitude: gpsMissing ? 0 : coords.longitude,
					accuracy: gpsMissing ? 0 : coords.accuracy,
					photo: best.toDataURL("image/jpeg", 0.92),
					place_pin: state.place || "",
					face_match_score: face.score == null ? "" : face.score,
					capture_seconds: duration,
				},
				callback(response) {
					const row = (response && response.message) || {};
					stopStream();
					state.notice = "";
					if (row.status === "Pending Approval") {
						const reason = row.hold_reason || "";
						const message = reason.indexOf("GPS failed") !== -1
							? __("GPS failed. This check-in is waiting for approval.")
							: row.face_match_status === "No reference photo"
								? __("There is no employee photo yet. This check-in is waiting for approval.")
								: row.face_match_status === "Not matched"
									? __("This photo does not match the employee photo. It is waiting for approval.")
									: __("Pending approval");
						frappe.show_alert({ message: message, indicator: "orange" });
					}
					load();
				},
			});
		}

		async function readFace(canvas) {
			const api = await ensureModels();
			if (!api) return { score: null };
			const options = new api.TinyFaceDetectorOptions({ inputSize: 224, scoreThreshold: 0.5 });
			const found = await api.detectAllFaces(canvas, options).withFaceLandmarks().withFaceDescriptors();
			if (!found.length) return { error: __(MSG_NONE) };
			if (found.length > 1) return { error: __(MSG_MANY) };
			const reference = (state.me || {}).reference_photo;
			if (!reference) return { score: null };
			const known = await referenceDescriptor(api, reference, options);
			if (!known) return { score: null };
			const distance = api.euclideanDistance(found[0].descriptor, known);
			if (distance <= MATCH_MAX) return { score: Math.round(distance * 1000) / 1000 };
			return { score: Math.round(distance * 1000) / 1000 };
		}

		async function referenceDescriptor(api, url, options) {
			if (state.reference && state.reference.url === url) return state.reference.descriptor;
			const image = await loadImage(url);
			if (!image) return null;
			const found = await api.detectAllFaces(image, options).withFaceLandmarks().withFaceDescriptors();
			if (found.length !== 1) return null;
			state.reference = { url: url, descriptor: found[0].descriptor };
			return found[0].descriptor;
		}

		function loadImage(url) {
			return new Promise((resolve) => {
				const image = new Image();
				image.onload = () => resolve(image);
				image.onerror = () => resolve(null);
				image.src = url;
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
