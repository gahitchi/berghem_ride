# Italian manual: first runtime reconciliation

Source: owner-supplied Italian ZT125-U manual, printed p44 / PDF p46, evidence registry profiles/bikes/zontes-zt125-u-2024-italian-manual.json (SHA256 recorded there). This pass relies on the registered evidence, not a new inspection of the original PDF.

The existing opt-in road-preview --powertrain-candidate now uses 150 kg running motorcycle mass + the existing comparison rider assumption of 75 kg = 225 kg lumped total, 1.355 m wheelbase, 110/70-17 front and 130/70-17 rear nominal tyre dimensions. The nominal tyre radii are 0.2929 m and 0.3069 m (rim bead seat radius + nominal sidewall height), not measured unloaded or loaded rolling radii. Wheel spin initialization, nominal axle heights, wheel inertia radius factor, road support sampling and visual tyre envelope follow the selected dimensions. Wheel mass assumptions, collision-box inertia, center of mass, fork rake, rear suspension, spring rates, damper settings, braking and grip remain provisional. Static spawn placement is a diagnostic approximation, not a measured sag or slope solver.

Synthetic headless baseline retains 241 kg, 1.4 m and equal .30 m radii. Default road preview without the candidate flag remains unchanged. Existing fuel calibration and drivetrain untouched. The stylized presentation is not the final replica; only its tyre envelopes change. Candidate telemetry exposes the mass and dimensions, with no production admission.

Full profile remains unqualified. The 150 kg nominal includes operating fluids per manual running-mass label; actual fuel mass distribution and changing mass are not modeled. No new claims regarding exact fitment, centre of gravity, dynamic load, suspension performance or handling. Next: reconcile packaging/visual landmarks, PKE and instrument behaviours, brakes and preload evidence; obtain missing physical parameters from component documentation before calibration.

No build, CI, or runtime qualification performed: MVP-first testing deferral. Original manual not redistributed.
