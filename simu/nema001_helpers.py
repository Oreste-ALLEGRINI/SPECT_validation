#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import opengate.contrib.spect.ge_discovery_nm670 as nm670
from opengate.contrib.spect.spect_helpers import add_fake_table
from spect_helpers import *
from pathlib import Path


def set_nema001_simulation(sim, simu_name, collimator, source_config, rad):

    # main options
    # sim.visu = True
    sim.visu_type = "vrml_file_only"
    sim.visu_filename = "spatial_resolution_tomo.wrl"
    sim.number_of_threads = 30
    sim.progress_bar = True
    sim.output_dir = Path("tomo_spatial_res") / simu_name

    # units
    sec = gate.g4_units.s
    min = gate.g4_units.min
    mm = gate.g4_units.mm
    cm = gate.g4_units.cm
    m = gate.g4_units.m
    Bq = gate.g4_units.Bq

    # acquisition param
    time = 5 * min
    activity = 3e7 * Bq / sim.number_of_threads
    if sim.visu:
        time = 1 * sec
        activity = 100 * Bq
        sim.number_of_threads = 1

    # world
    world = sim.world
    world.size = [2 * m, 2 * m, 2 * m]
    world.material = "G4_AIR"

    # spect head
    head, colli, crystal = nm670.add_spect_head(
        sim,
        "spect",
        collimator_type= collimator,
        rotation_deg=15,
        crystal_size="5/8",
        debug=sim.visu,
    )
    #nm670.rotate_gantry(head, radius=0 * cm, start_angle_deg=0)

    # phantom + (fake) table
    table = add_fake_table(sim, "table")
    table.translation = [0, 20.65 * cm, 0]
    glass_tube = add_phantom(sim, "phantom")
    phantom_support = add_phantom_support(sim, "phantom_support")

    # source with AA to speedup
    # setup for 1 source
    container1 = sim.volume_manager.get_volume(f"phantom_source_container")
    container2 = sim.volume_manager.get_volume(f"phantom_source_container2")
    container3 = sim.volume_manager.get_volume(f"phantom_source_container3")
    src = add_sources_spatial_resolution_diff(sim, "source1", "source2", "source3", container1, container2, container3, rad) # , [head.name]
    src.activity = activity

    # physics
    sim.physics_manager.physics_list_name = "G4EmStandardPhysics_option3"
    sim.physics_manager.set_production_cut("world", "all", 10 * mm)
    sim.physics_manager.set_production_cut("phantom", "all", 2 * mm)
    sim.physics_manager.set_production_cut(crystal.name, "all", 2 * mm)

    # digitizer : probably not correct
    if rad == "Lu177":
        digit = add_digitizer_lu177_wip(sim, crystal.name, "digitizer", False)
    elif rad == "Tc99m":
        digit = add_digitizer_tc99m_wip(sim, crystal.name, "digitizer", False)
    else:
        digit = add_digitizer_tc99m_wip(sim, crystal.name, "digitizer", False) # to be set for other radionuclide
    
    proj = digit.find_module("projection")
    proj.output_filename = f"{simu_name}_projection.mhd"
    print(f"Projection size: {proj.size}")
    print(f"Projection spacing: {proj.spacing} mm")
    print(f"Projection output: {proj.get_output_path()}")
    digit_blur = digit.find_module("digitizer_sp_blur")

    # add stat actor
    stats = sim.add_actor("SimulationStatisticsActor", "stats")
    stats.track_types_flag = True
    stats.output_filename = f"{simu_name}_stats.txt"

    # timing
    sim.run_timing_intervals = [[0, time]]

    return head, glass_tube, digit_blur