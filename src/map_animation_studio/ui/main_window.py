        filename, _ = QFileDialog.getOpenFileName(
            self, "Choose preprocessed target mask", str(self.project_folder / "frames"),
            "Image files (*.png *.jpg *.jpeg *.bmp);;All files (*.*)",
        )
        if not filename:
            return
        graph = self.road_graph
        matching_settings = dict(self.project_data.get("matching", {}))
        output = self.project_folder / "matching" / f"{Path(filename).stem}_matched.png"
        config = MatchingConfig(
            road_drawing_weight=float(matching_settings.get("road_drawing_weight", 0.5)),
            road_density_weight=float(matching_settings.get("road_density_weight", 0.5)),
            contour_tolerance_px=float(matching_settings.get("contour_tolerance_px", 5.0)),
            max_edges=int(matching_settings.get("max_edges", 5000)),
            min_score=float(matching_settings.get("min_score", 0.05)),
            temporal_coherence=float(matching_settings.get("temporal_coherence", 0.7)),
            viewport_crop=tuple(matching_settings.get("viewport_crop", (0.0, 0.0, 1.0, 1.0))),
            rotation_degrees=float(matching_settings.get("rotation_degrees", 0.0)),
            multi_scale_weight=float(matching_settings.get("multi_scale_weight", 0.15)),
            skeleton_weight=float(matching_settings.get("skeleton_weight", 0.10)),
            optical_flow_weight=float(matching_settings.get("optical_flow_weight", 0.10)),
        )

        def operation(progress):
            progress(0, 1)
            target_mask = cv2.imread(filename, cv2.IMREAD_GRAYSCALE)
            if target_mask is None:
                raise MatchingError(f"Could not read target mask: {filename}")
            result = match_road_graph_to_mask(graph, target_mask, config=config)
            metadata = save_match_result(result, output)
            progress(1, 1)