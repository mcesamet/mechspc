# Sprint 1 | From chemistry record to a 3D part

[Project plan](PROJECT_PLAN.md) · [Camera reference case](CAMERA.md)

**Goal** · From a fresh Docker installation, create a camera spacer, choose a material and see the resulting cost, mass and thermal movement in a Next.js project. Open the material evidence and explain the result. Save, restart and reopen the comparison.

Two weeks with four contributors at 15 hours per week each. Schedule 24 hours per person and reserve six for review and unexpected work. Assign actual names at kickoff.

## Backlog

| ID | Owner | Hours | Depends on | Deliverable and acceptance |
|---|---|---:|---|---|
| M1 | Materials | 6 | — | Define identity, grade, processing, composition basis, evidence and rights fields with the simulation engineer. Include one incomplete record |
| M2 | Materials | 8 | M1 | Enter the three illustrative rows and source two candidate stock types. Mark unverified prices, missing chemistry and absent property ranges |
| M3 | Materials | 6 | M1 | Prepare a complete binary chemistry example, range cases and an independent worksheet for the spacer |
| M4 | Materials | 4 | M2 | Ask three builders how they obtain stock and verify values. Record evidence or remaining assumptions |
| S1 | Simulation | 5 | — | Define geometry, temperature, cost, units and result contract. Publish example JSON for web and platform work |
| S2 | Simulation | 7 | M1 | Implement fraction checks and mass-to-atomic conversion. Reject incomplete conversion inputs |
| S3 | Simulation | 8 | S1 | Implement cylindrical geometry, mass, signed expansion and whole-pack cost in Python with independent unit tests |
| S4 | Simulation | 4 | S2, S3, M3 | Compare outputs to independent references. Record limitations and regression fixtures |
| W1 | Web | 6 | — | Scaffold Next.js and TypeScript. Build an accessible project form, material picker and comparison table |
| W2 | Web | 8 | S1 | Implement a Three.js annulus with orbit controls, scale, dimensions and a WebGL fallback |
| W3 | Web | 6 | W1, S1 | Connect the form and revision API. Clear stale results when inputs change. Display evidence and constraints separately |
| W4 | Web | 4 | W2, W3 | Verify keyboard use, narrow screens and rapid changes. Older responses cannot overwrite newer results |
| P1 | Platform | 7 | — | Create Compose web, API and PostgreSQL services, dependency locks, health checks and local startup instructions |
| P2 | Platform | 7 | M1, S1 | Implement project revisions, schema migration and repeatable fixture import. Save original units and data versions |
| P3 | Platform | 6 | P1, P2, S3 | Wire calculation endpoints and automated tests. Verify restart retains projects and repeat import creates no duplicates |
| P4 | Platform | 4 | P3, W3 | Run a clean installation, document recovery and record CPU and memory use. No GPU required |

**Sequence** · On day one agree on the shared example and review ownership. By day five demonstrate the form and geometry against fixed fixtures, plus the calculator independently. By day eight connect the services. Reserve days nine and ten for review, restart tests and a recorded demo. If sourcing stalls, keep illustrative mode explicit.

## Acceptance checks

| Check | Expected outcome |
|---|---|
| Equal mass fractions of two fictional constituents with molar masses 10 and 20 g/mol | Atomic fractions 2/3 and 1/3. Converting back recovers 0.5 each within 10⁻⁹ |
| Two composition ranges of 60–70% each | Reject infeasible minima. An unspecified balance remains unknown |
| Unknown chemistry, known measured density | Allow a conditional mass estimate. Block composition conversion |
| Reference geometry | Volume 5,089.3801 mm³ within 0.0001 mm³. Masses and movement match the camera table within 0.005 g and 0.05 µm |
| Change 20 mm to 0.020 m | Same physical results within floating-point tolerance |
| Zero, negative and positive temperature change | Zero movement, contraction and expansion for the example materials. Compare absolute movement with the limit |
| Inner diameter ≥ outer diameter, negative price or nonfinite value | Identify the invalid field and suppress stale results |
| Grade lacks expansion data or measured range excludes the scenario | Show unknown drift and withhold a complete engineering assessment |
| Price unavailable | Display missing cost. Never assume free stock |
| Toggle mesh detail or disable WebGL | Numerical results remain unchanged and available in the table |
| Edit a saved material then reopen an earlier run | Earlier run retains the original revision and results |
| Restart services and import the example twice | Project remains readable and fixture IDs stay unique |

## Demo and decision

Run the planned command `docker compose up --build` on a clean machine. Create the 20 mm spacer, swap A for B, explain the 37.6 µm increase in drift, then return to A and raise the temperature change to 60 K. Confirm that the earlier run is unchanged. Ask a teammate to locate the missing qualification evidence.

Proceed when the workflow and numerical checks pass. If the 3D viewer is delayed, use the table to continue scientific testing and keep the viewer on the outstanding list. Do not describe a fixture match as physical validation.
