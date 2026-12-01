// Check in for the signed-in employee. Camera and location start only on the button tap.
(function () {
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

	function mount(parent) {
		if (!parent) return;
		ensureStyle();
		const root = document.createElement("section");
		root.className = "check-day";
		parent.appendChild(root);
		const state = { me: null, place: "", stream: null };

		root.addEventListener("click", (event) => {
			const action = event.target.closest("[data-act]");
			if (!action) return;
			if (action.dataset.act === "punch") beginPunch();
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
			const label = me.open_in ? __("Check out") : __("Check in");
			root.innerHTML =
				"<h2>" + esc(__("Today")) + "</h2>" +
				(me.employee
					? "<p><strong>" + esc(me.employee_name) + "</strong> · " + esc(me.staff_kind || __("Staff type not set")) +
						(status ? " · " + esc(status) : "") + "</p>"
					: "") +
				(blocked ? "<p class=\"check-warn\">" + esc(blocked) + "</p>" : "") +
				where +
				'<video class="check-video" playsinline autoplay muted hidden></video>' +
				'<canvas class="check-frame" hidden></canvas>' +
				(me.employee && !blocked
					? '<button type="button" class="check-go" data-act="punch">' + esc(label) + "</button>"
					: "");
			const select = root.querySelector(".check-place");
			if (select) select.value = state.place || "";
			if (state.stream) {
				const video = root.querySelector(".check-video");
				if (video) {
					video.hidden = false;
					video.srcObject = state.stream;
				}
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
			const geo = new Promise((resolve, reject) => {
				navigator.geolocation.getCurrentPosition(resolve, reject, { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 });
			});
			const camera = navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: false });
			Promise.all([camera, geo])
				.then(([stream, position]) => captureAndSend(stream, position))
				.catch(() => frappe.msgprint(__("Allow the camera and location, then try again.")));
		}

		function captureAndSend(stream, position) {
			stopStream();
			state.stream = stream;
			const video = root.querySelector(".check-video");
			const canvas = root.querySelector(".check-frame");
			if (!video || !canvas) return;
			video.hidden = false;
			video.srcObject = stream;
			const snap = () => {
				if (!video.videoWidth) return;
				canvas.width = video.videoWidth;
				canvas.height = video.videoHeight;
				canvas.getContext("2d").drawImage(video, 0, 0);
				const photo = canvas.toDataURL("image/jpeg", 0.85);
				stopStream();
				const coords = position.coords;
				frappe.call({
					method: "melliflous_branding.team_records.punch",
					args: {
						log_type: state.me && state.me.open_in ? "OUT" : "IN",
						latitude: coords.latitude,
						longitude: coords.longitude,
						accuracy: coords.accuracy,
						photo: photo,
						place_pin: state.place || "",
					},
					callback(response) {
						const row = (response && response.message) || {};
						if (row.status === "Pending Approval") {
							frappe.show_alert({ message: __("Pending approval"), indicator: "orange" });
						}
						load();
					},
				});
			};
			if (video.readyState >= 2 && video.videoWidth) snap();
			else video.onloadeddata = snap;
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
			".check-video{width:100%;background:#111;border-radius:12px;min-height:180px}" +
			".check-warn{color:#b45309}";
		document.head.appendChild(style);
	}

	window.melliflousMountAttendance = mount;
})();
