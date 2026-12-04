extends SceneTree

const RangePreview := preload("res://scripts/download_range_preview.gd")


func _initialize() -> void:
    call_deferred("_run")


func _run() -> void:
    var launcher: Control = load("res://scenes/launcher.tscn").instantiate()
    root.add_child(launcher)
    await process_frame
    # Use the exact candidate shape from the place-search worker; no network in UI test.
    var first: Dictionary = {
        "name": "武汉长江大桥", "area_name": "武汉长江大桥片区", "district": "湖北 · 武汉",
        "osm_id": "90001", "osm_type": "way",
        "lon": 114.282024, "lat": 30.551991, "pin_lon": 114.285, "pin_lat": 30.55,
        "radius": 1.2, "extent": [114.277, 30.545, 114.286, 30.556],
    }
    var second: Dictionary = first.duplicate()
    second.merge({"osm_id": "90002", "name": "另一处", "lon": 114.3, "radius": 0.8}, true)
    launcher._open_region_downloader()
    assert(launcher._region_download_button.disabled)
    assert(launcher._region_download_button.get_parent().get_index() == 1)
    assert(launcher._region_download_button.get_parent().get_parent() == launcher._regions_popup.get_child(0, false))
    launcher.show_region_candidates([first, second], false)
    launcher._region_candidate_list.select(0)
    launcher._region_candidate_list.item_selected.emit(0)
    launcher._region_preview_link.pressed.emit()
    assert(not launcher._region_download_button.disabled)
    launcher._range_canvas.set_active(false)
    await process_frame
    assert(launcher._range_popup.visible)
    assert(launcher._region_range_bar.visible)
    assert(is_equal_approx(launcher._regions_radius.value, 1.2))
    var preview = launcher._range_canvas
    assert(preview.has_range)
    assert(preview._visible_keys().size() <= 9)
    var old := RangePreview.download_bounds(first.lon, first.lat, 1.2)
    launcher._range_radius_control.value = 1.8
    assert(is_equal_approx(preview.radius_km, 1.8))
    assert(is_equal_approx(launcher._regions_radius.value, 1.8))
    assert("1.8 公里" in launcher._range_coordinates.text)
    var actual := RangePreview.download_bounds(first.lon, first.lat, 1.8)
    assert(actual.size.x > old.size.x * 1.49)
    assert(abs(actual.position.x - 114.26325) < 0.00003)
    var ring := RangePreview.radius_points(first.lon, first.lat, 1.8)
    assert(ring.size() == 73)
    assert(ring[0].distance_to(ring[72]) < 0.00001)
    var north_km: float = (ring[0].y - first.lat) * 111.195
    assert(abs(north_km - 1.8) < 0.002)

    var job: Array[Dictionary] = []
    # Disconnect worker only in this automated test to see the exact submitted payload.
    for entry in launcher.regional_download_requested.get_connections():
        launcher.regional_download_requested.disconnect(entry["callable"])
    launcher.regional_download_requested.connect(func(payload: Dictionary): job.append(payload))
    launcher._range_popup.hide()
    launcher._submit_region_download()
    assert(job.size() == 1)
    assert(is_equal_approx(job[0].radius, 1.8))
    assert(is_equal_approx(job[0].lon, first.lon) and is_equal_approx(job[0].lat, first.lat))

    launcher._region_candidate_list.select(1)
    launcher._region_candidate_list.item_selected.emit(1)
    launcher._region_preview_link.pressed.emit()
    assert(not launcher._region_download_button.disabled)
    launcher._range_canvas.set_active(false)
    assert(is_equal_approx(preview.radius_km, 0.8))
    launcher._range_popup.hide()

    launcher._region_manual.show()
    launcher._regions_lon.text = "120.02495"
    launcher._regions_lat.text = "35.77513"
    launcher._regions_name.text = "海大西海岸片区"
    launcher._regions_radius.value = 2.0
    launcher._sync_region_range()
    launcher._open_range_preview()
    launcher._range_canvas.set_active(false)
    assert(abs(preview.center.x - 120.02495) < 0.00001)
    launcher._range_popup.hide()
    launcher._submit_region_download()
    assert(job.size() == 2 and is_equal_approx(job[1].radius, 2.0))
    assert(is_equal_approx(job[1].lon, 120.02495) and is_equal_approx(job[1].lat, 35.77513))
    print("DOWNLOAD_RANGE_OK")
    launcher.queue_free()
    await process_frame
    quit()
