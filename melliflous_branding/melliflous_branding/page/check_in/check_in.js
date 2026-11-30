// Live camera and GPS only. There is no gallery picker and no typed location.
frappe.pages["check-in"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Check in"), single_column: true });
	ensureCheckStyle();
	const root = document.createElement("div");
	root.className = "check-day";
	page.main.append(root);
	const state = { photo: "", accuracy: null, latitude: null, longitude: null, place: "", stream: null };

	root.addEventListener("click", (event) => {
		const action = event.target.closest("[data-act]");
		if (!action) return;
		const act = action.dataset.act;
		if (act === "camera") startCamera();
		if (act === "capture") captureFrame();
		if (act === "locate") locate();
		if (act === "punch") sendPunch();
		if (act === "propose") proposePin();
	});

	function load() {
		frappe.call({
			method: "melliflous_branding.team_records.my_attendance",
			callback(response) {
				state.me = (response && response.message) || {};
				draw();
			},
		});
	}

	function draw() {
		const me = state.me || {};
		if (!me.employee) {
			root.innerHTML = "<p>" + esc(__("Your user is not linked to an Employee. Ask AJ.")) + "</p>";
			return;
		}
		const field = me.staff_kind === "Field sales" || me.staff_kind === "Van";
		const site = me.work_location || {};
		const placeOptions = (me.places || [])
			.map((place) => '<option value="' + esc(place.name) + '">' + esc(place.place_name) + "</option>")
			.join("");
		const where = field
			? '<label>' + esc(__("Shop or market")) + '<select class="check-place"><option value="">' +
				esc(__("Choose")) + "</option>" + placeOptions + "</select></label>" +
				'<button type="button" data-act="propose">' + esc(__("Propose a new pin")) + "</button>"
			: "<p>" + esc(site.location_name || __("No site assigned")) + "</p>";
		const accuracy = state.accuracy == null ? esc(__("Location not read yet")) : esc(__("Accuracy")) + " " + Math.round(state.accuracy) + " m";
		const weak = state.accuracy != null && state.accuracy > 40;
		const warn = weak
			? "<p class=\"check-warn\">" + esc(__("This fix is weak. Submit it and it will wait for approval.")) + "</p>"
			: "";
		const pending = me.pending ? "<p class=\"check-pending\">" + esc(__("Pending approval")) + "</p>" : "";
		const action = me.open_in ? __("Check out") : __("Check in");
		root.innerHTML =
			"<p><strong>" + esc(me.employee_name) + "</strong> · " + esc(me.staff_kind || __("Staff type not set")) + "</p>" +
			pending +
			where +
			'<video class="check-video" playsinline autoplay muted></video>' +
			'<canvas class="check-frame" hidden></canvas>' +
			'<button type="button" data-act="camera">' + esc(__("Start camera")) + "</button>" +
			'<button type="button" data-act="capture">' + esc(__("Take photo")) + "</button>" +
			'<button type="button" data-act="locate">' + esc(__("Read location")) + "</button>" +
			"<p class=\"check-accuracy\">" + accuracy + "</p>" + warn +
			(me.open_in ? "<p>" + esc(__("Check out before you leave.")) + "</p>" : "") +
			'<button type="button" class="check-go" data-act="punch">' + esc(action) + "</button>";
		const video = root.querySelector(".check-video");
		if (state.stream && video) video.srcObject = state.stream;
		const select = root.querySelector(".check-place");
		if (select) {
			select.value = state.place || "";
			select.addEventListener("change", () => {
				state.place = select.value;
			});
		}
	}

	async function startCamera() {
		if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
			frappe.msgprint(__("This browser has no camera."));
			return;
		}
		state.stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false });
		const video = root.querySelector(".check-video");
		if (video) video.srcObject = state.stream;
	}

	function captureFrame() {
		const video = root.querySelector(".check-video");
		const canvas = root.querySelector(".check-frame");
		if (!video || !video.videoWidth || !canvas) {
			frappe.msgprint(__("Start the camera, then take the photo."));
			return;
		}
		canvas.width = video.videoWidth;
		canvas.height = video.videoHeight;
		canvas.getContext("2d").drawImage(video, 0, 0);
		state.photo = canvas.toDataURL("image/jpeg", 0.85);
		frappe.show_alert({ message: __("Photo taken"), indicator: "green" });
	}

	function locate() {
		if (!navigator.geolocation) {
			frappe.msgprint(__("This browser has no location."));
			return;
		}
		navigator.geolocation.getCurrentPosition(
			(position) => {
				state.latitude = position.coords.latitude;
				state.longitude = position.coords.longitude;
				state.accuracy = position.coords.accuracy;
				draw();
			},
			() => frappe.msgprint(__("Turn on location and try again.")),
			{ enableHighAccuracy: true, timeout: 20000, maximumAge: 0 }
		);
	}

	function sendPunch() {
		const me = state.me || {};
		if (me.pending) {
			frappe.msgprint(__("Pending approval"));
			return;
		}
		if (!state.photo) {
			frappe.msgprint(__("Take a live photo. A saved picture is not accepted."));
			return;
		}
		if (state.accuracy == null || state.latitude == null) {
			frappe.msgprint(__("Turn on location and try again."));
			return;
		}
		frappe.call({
			method: "melliflous_branding.team_records.punch",
			args: {
				log_type: me.open_in ? "OUT" : "IN",
				latitude: state.latitude,
				longitude: state.longitude,
				accuracy: state.accuracy,
				photo: state.photo,
				place_pin: state.place || "",
			},
			callback(response) {
				const row = (response && response.message) || {};
				state.photo = "";
				if (row.status === "Pending Approval") {
					frappe.show_alert({ message: __("Pending approval"), indicator: "orange" });
				}
				load();
			},
		});
	}

	function proposePin() {
		if (state.accuracy == null || state.accuracy > 40 || state.latitude == null) {
			frappe.msgprint(__("Read a sharp location before saving a pin."));
			return;
		}
		const place_name = window.prompt(__("Shop or market name"));
		if (!place_name) return;
		frappe.call({
			method: "melliflous_branding.team_records.propose_place",
			args: {
				place_name,
				latitude: state.latitude,
				longitude: state.longitude,
				accuracy: state.accuracy,
			},
			callback() {
				frappe.msgprint(__("Saved. AJ has to approve it before you can check in there."));
			},
		});
	}

	load();
};

function ensureCheckStyle() {
	if (document.getElementById("check-day-style")) return;
	const style = document.createElement("style");
	style.id = "check-day-style";
	style.textContent =
		".check-day{max-width:480px;display:flex;flex-direction:column;gap:10px}.check-day button,.check-day select{min-height:44px;font-size:16px}" +
		".check-video{width:100%;background:#111;border-radius:12px;min-height:180px}.check-go{font-weight:700}.check-warn{color:#b45309}";
	document.head.appendChild(style);
}

function esc(value) {
	return frappe.utils.escape_html(value == null ? "" : String(value));
}
