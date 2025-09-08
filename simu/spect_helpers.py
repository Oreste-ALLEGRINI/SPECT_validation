#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import opengate as gate
import numpy as np
from scipy.spatial.transform import Rotation
import opengate.contrib.spect.siemens_intevo as intevo
from opengate.actors.digitizers import Digitizer
from opengate.sources.utility import get_spectrum

def add_digitizer_intevo_lu177(sim, name, crystal_name):
    """
    FIXME : to put contrib.spect.siemens_intevo
    """
    # hits
    hits = sim.add_actor("DigitizerHitsCollectionActor", f"hits_{name}")
    hits.attached_to = crystal_name
    hits.output_filename = ""  # No output
    hits.attributes = [
        "PostPosition",
        "TotalEnergyDeposit",
        "PreStepUniqueVolumeID",
        "PostStepUniqueVolumeID",
        "GlobalTime",
    ]

    # singles
    singles = sim.add_actor("DigitizerAdderActor", f"singles_{name}")
    singles.attached_to = crystal_name
    singles.input_digi_collection = hits.name
    # sc.policy = "EnergyWeightedCentroidPosition"
    singles.policy = "EnergyWinnerPosition"
    singles.output_filename = ""  # No output
    singles.group_volume = None

    # efficiency actor
    eff = sim.add_actor("DigitizerEfficiencyActor", f"singles_{name}_eff")
    eff.attached_to = crystal_name
    eff.input_digi_collection = singles.name
    eff.efficiency = 0.86481  # FIXME probably wrong, to evaluate
    eff.efficiency = 1.0
    eff.output_filename = ""  # No output

    # energy blur
    keV = gate.g4_units.keV
    MeV = gate.g4_units.MeV
    ene_blur = sim.add_actor("DigitizerBlurringActor", f"singles_{name}_eblur")
    ene_blur.output_filename = ""
    ene_blur.attached_to = crystal_name
    ene_blur.input_digi_collection = eff.name
    ene_blur.blur_attribute = "TotalEnergyDeposit"
    ene_blur.blur_method = "Linear"
    ene_blur.blur_resolution = 0.13
    ene_blur.blur_reference_value = 80 * keV
    ene_blur.blur_slope = -0.09 * 1 / MeV

    # spatial blurring
    mm = gate.g4_units.mm
    spatial_blur = sim.add_actor(
        "DigitizerSpatialBlurringActor", f"singles_{name}_sblur"
    )
    spatial_blur.output_filename = ""
    spatial_blur.attached_to = crystal_name
    spatial_blur.input_digi_collection = ene_blur.name
    spatial_blur.blur_attribute = "PostPosition"
    spatial_blur.blur_fwhm = 3.9 * mm
    spatial_blur.keep_in_solid_limits = True

    # energy windows
    singles_ene_windows = sim.add_actor(
        "DigitizerEnergyWindowsActor", f"singles_{name}_ene_windows"
    )
    channels = [
        {"name": f"spectrum_{name}", "min": 3 * keV, "max": 515 * keV},
        {"name": f"scatter1_{name}", "min": 96 * keV, "max": 104 * keV},
        {"name": f"peak113_{name}", "min": 104.52 * keV, "max": 121.48 * keV},
        {"name": f"scatter2_{name}", "min": 122.48 * keV, "max": 133.12 * keV},
        {"name": f"scatter3_{name}", "min": 176.46 * keV, "max": 191.36 * keV},
        {"name": f"peak208_{name}", "min": 192.4 * keV, "max": 223.6 * keV},
        {"name": f"scatter4_{name}", "min": 224.64 * keV, "max": 243.3 * keV},
    ]
    singles_ene_windows.attached_to = crystal_name
    singles_ene_windows.input_digi_collection = spatial_blur.name
    singles_ene_windows.channels = channels
    singles_ene_windows.output_filename = ""  # No output

    # projection
    deg = gate.g4_units.deg
    proj = sim.add_actor("DigitizerProjectionActor", f"projections_{name}")
    proj.attached_to = crystal_name
    proj.input_digi_collections = [x["name"] for x in channels]
    proj.spacing = [4.7951998710632 * mm, 4.7951998710632 * mm]
    proj.size = [128, 128]
    proj.output_filename = "proj.mhd"
    proj.origin_as_image_center = True
    # plane orientation
    proj.detector_orientation_matrix = Rotation.from_euler(
        "yx", (90, 90), degrees=True
    ).as_matrix()

    return proj


def add_intevo_two_heads(sim, name, colli_type, radius):
    """
    FIXME : to put contrib.spect.siemens_intevo
    """
    heads = []
    crystals = []
    for i in range(2):
        head, colli, crystal = intevo.add_spect_head(
            sim, f"{name}_{i}", collimator_type=colli_type, debug=sim.visu
        )
        heads.append(head)
        crystals.append(crystal)
    # this head translation is not used (only to avoid overlap warning at initialisation)
    heads[0].translation = [radius, 0, 0]
    heads[1].translation = [-radius, 0, 0]

    return heads, crystals


def rotate_gantry(
    head, radius, initial_rotation, start_angle_deg, step_angle_deg, nb_angle
):
    # compute the nb translation and rotation
    translations = []
    rotations = []
    current_angle_deg = start_angle_deg
    for r in range(nb_angle):
        # print(f'Angle {r} = {current_angle_deg}')
        t, rot = gate.geometry.utility.get_transform_orbiting(
            [radius, 0, 0], "Z", current_angle_deg
        )
        rot = Rotation.from_matrix(rot)
        rot = rot * initial_rotation
        rot = rot.as_matrix()
        translations.append(t)
        rotations.append(rot)
        current_angle_deg += step_angle_deg

    # set the motion for the SPECT head
    head.add_dynamic_parametrisation(translation=translations, rotation=rotations)


def create_wood_material(sim):
    # https://geant4-forum.web.cern.ch/t/how-to-implement-specific-materials-like-pur-and-paper/9184
    # C18 H13 N3 Na2O8 S2
    elems = ["C", "H", "N", "Na", "S"]
    nbAtoms = [18, 13, 2, 208, 2]
    gcm3 = gate.g4_units.g_cm3
    sim.volume_manager.material_database.add_material_nb_atoms(
        "WoodFibers", elems, nbAtoms, 0.6 * gcm3
    )


def add_phantom_energy_resolution(sim, name):
    # def
    mm = gate.g4_units.mm
    red = [1, 0.7, 0.7, 0.8]
    blue = [0.5, 0.5, 1, 0.8]
    gray = [0.5, 0.5, 0.5, 1]

    # source glass tube
    syringue = sim.add_volume("Tubs", f"{name}")
    syringue.rmin = 0 * mm
    syringue.rmax = 10 * mm
    syringue.dz = 70 * mm / 2.0
    syringue.translation = [-2700 * mm, 0, -30 * mm]
    syringue.material = "G4_PLEXIGLASS"
    # syringue.material = "G4_Pyrex_Glass"
    # glass_tube.material = "G4_GLASS_LEAD"
    # glass_tube.material = "G4_GLASS_PLATE"
    syringue.color = blue

    # source container
    container = sim.add_volume("Tubs", f"{name}_source_container")
    container.mother = syringue
    container.rmin = 0
    container.rmax = 8 * mm
    container.dz = 1 * mm / 2.0 * mm
    container.material = "G4_AIR"
    container.color = red
    container.translation = [0, 0, 30 * mm]

    # water cube (to mimic Gantry and CT part)
    gantry = sim.add_volume("Box", f"{name}_gantry")
    gantry.size = [2000 * mm, 2000 * mm, 1000 * mm]
    gantry.translation = [0, 0, 1000 * mm]
    gantry.material = "G4_WATER"
    gantry.color = blue

    # concrete wall (to simulate the wall backside the syringue)
    concrete_wall = sim.add_volume("Box", f"{name}_concrete_wall")
    concrete_wall.size = [1000 * mm, 3000 * mm, 3000 * mm]
    concrete_wall.translation = [-3300 * mm, 0, 0 * mm]
    concrete_wall.material = "G4_CONCRETE"
    concrete_wall.color = blue

    # support polystyrene
    # polystyrene = sim.add_volume("Box", f"{name}_polystyrene")
    # polystyrene.size = [590 * mm, 50 * mm, 400 * mm]
    # polystyrene.translation = [
    #     0,
    #     cardboard.translation[1] - cardboard.size[1] / 2 - polystyrene.size[1] / 2,
    #     polystyrene.size[2] / 2 - cardboard.size[2] / 2,
    # ]
    # polystyrene.material = "G4_POLYSTYRENE"
    # polystyrene.color = red

    return syringue

def add_phantom_energy_resolution_NEMA(sim, name, source_orientation):
    # def
    mm = gate.g4_units.mm
    red = [1, 0.7, 0.7, 0.8]
    blue = [0.5, 0.5, 1, 0.8]
    gray = [0.5, 0.5, 0.5, 1]

    # source glass tube
    counting_vial = sim.add_volume("Tubs", f"{name}")
    counting_vial.rmin = 0 * mm
    counting_vial.rmax = 5 * mm
    counting_vial.dz = 20 * mm / 2.0
    counting_vial.translation = [-2700 * mm, 0, -9 * mm]
    counting_vial.material = "G4_PLEXIGLASS"
    # counting_vial.material = "G4_Pyrex_Glass"
    # glass_tube.material = "G4_GLASS_LEAD"
    # glass_tube.material = "G4_GLASS_PLATE"
    counting_vial.color = blue

    # source container
    container = sim.add_volume("Tubs", f"{name}_source_container")
    container.mother = counting_vial
    container.rmin = 0
    container.rmax = 1 * mm
    container.dz = 1 * mm / 2.0 * mm
    container.material = "G4_AIR"
    container.color = red
    container.translation = [0, 0, 9.5 * mm]

    # source collimation
    source_colli = sim.add_volume("Tubs", f"{name}_source_collimator")
    source_colli.rmin = 0 * mm
    source_colli.rmax = 28 * mm
    source_colli.dz = 77 * mm / 2.0
    source_colli.translation = [-2700 * mm, 14 * mm, -35 * mm]
    source_colli.material = "Lead"
    
    source_colli_container = sim.add_volume("Tubs", f"{name}_source_colli_container")
    source_colli_container.mother = source_colli
    source_colli_container.rmin = 0 * mm
    source_colli_container.rmax = 19 * mm
    source_colli_container.dz = 60 * mm / 2.0
    source_colli_container.translation = [0, 0, 8.501 * mm]
    source_colli_container.color = red
    source_colli_container.material = "G4_AIR"
    
    copper_plates = sim.add_volume("Box", f"{name}_copper_plates")
    copper_plates.size = [100 * mm, 100 * mm, 2 * mm]
    copper_plates.translation = [-2700 * mm, 20 * mm, 5 * mm]
    copper_plates.material = "G4_Cu"
    
    if source_orientation == "X":
        source_colli.rotation = Rotation.from_euler("Y", 90, degrees=True).as_matrix()
        source_colli.translation = [-2727.5 * mm, 14 * mm, 0 * mm]
        copper_plates.rotation = Rotation.from_euler("Y", 90, degrees=True).as_matrix()
        copper_plates.translation = [-2685 * mm, 20 * mm, 0 * mm]

    # water cube (to mimic Gantry and CT part)
    gantry = sim.add_volume("Box", f"{name}_gantry")
    gantry.size = [2000 * mm, 2000 * mm, 1000 * mm]
    gantry.translation = [0, 0, 1000 * mm]
    gantry.material = "G4_WATER"
    gantry.color = blue

    # concrete wall (to simulate the wall backside the vial)
    concrete_wall = sim.add_volume("Box", f"{name}_concrete_wall")
    concrete_wall.size = [1000 * mm, 3000 * mm, 3000 * mm]
    concrete_wall.translation = [-3300 * mm, 0, 0 * mm]
    concrete_wall.material = "G4_CONCRETE"
    concrete_wall.color = blue

    # support polystyrene
    # polystyrene = sim.add_volume("Box", f"{name}_polystyrene")
    # polystyrene.size = [590 * mm, 50 * mm, 400 * mm]
    # polystyrene.translation = [
    #     0,
    #     cardboard.translation[1] - cardboard.size[1] / 2 - polystyrene.size[1] / 2,
    #     polystyrene.size[2] / 2 - cardboard.size[2] / 2,
    # ]
    # polystyrene.material = "G4_POLYSTYRENE"
    # polystyrene.color = red

    return counting_vial


def add_source_energy_resolution(sim, name, container, rad="Tc99m", aa_volumes=None):
    spectrum = get_spectrum(rad, "gamma")
    source = sim.add_source("GenericSource", name)
    source.attached_to = container.name
    source.particle = "gamma"
    source.position.type = "cylinder"
    source.position.radius = container.rmax
    source.position.dz = container.dz
    source.direction.type = "iso"
    source.energy.type = "spectrum_discrete"
    source.energy.spectrum_energies = spectrum.energies
    source.energy.spectrum_weights = spectrum.weights
    if rad == "Lu177":
        source.energy.spectrum_energies = np.append(source.energy.spectrum_energies, 0.0546)
        source.energy.spectrum_weights = np.append(source.energy.spectrum_weights, 0.016)
        source.energy.spectrum_energies = np.append(source.energy.spectrum_energies, 0.0558)
        source.energy.spectrum_weights = np.append(source.energy.spectrum_weights, 0.028)
        print(source.energy.spectrum_energies)
        print(source.energy.spectrum_weights)
    
    if aa_volumes is not None:
        source.direction.acceptance_angle.volumes = aa_volumes
        source.direction.acceptance_angle.intersection_flag = True
        source.direction.acceptance_angle.skip_policy = "SkipEvents"
    return source

def add_digitizer_lu177_wip(sim, crystal_name, name, spectrum_channel=True):
    # create main chain
    mm = gate.g4_units.mm
    digitizer = Digitizer(sim, crystal_name, name)

    # Singles
    sc = digitizer.add_module("DigitizerAdderActor", f"{name}_singles")
    sc.group_volume = None
    sc.policy = "EnergyWeightedCentroidPosition"

    # energy blurring
    keV = gate.g4_units.keV
    # (3/8” Crystal) = Intrinsic Energy Resolution (Tc-99m @ 20 kcps) UFOV FWHM ≤ 6.3%
    eb = digitizer.add_module("DigitizerBlurringActor", f"{name}_blur")
    eb.blur_attribute = "TotalEnergyDeposit"
    #eb.blur_method = "InverseSquare"
    #eb.blur_resolution = 0.098  # ??? 0.098 for 208 keV and 0.112 for 113 keV
    #eb.blur_reference_value = 208 * keV

    eb.blur_method = "Linear"
    eb.blur_slope = 0.062  # ???
    eb.blur_resolution = 0.089
    eb.blur_reference_value = 140.57 * keV
    eb.write_to_disk = True

    # spatial blurring
    sb = digitizer.add_module("DigitizerSpatialBlurringActor", f"{name}_sp_blur")
    sb.attached_to = crystal_name
    sb.blur_attribute = "PostPosition"
    sb.blur_fwhm = 10.3 * mm  # ???
    sb.keep_in_solid_limits = True

    # energy windows (Energy range. 35-588 keV)
    cc = digitizer.add_module("DigitizerEnergyWindowsActor", f"{name}_energy_window")
    channels = [
        {"name": f"spectrum", "min": 3 * keV, "max": 300 * keV},
        {"name": f"scatter", "min": 169.1 * keV, "max": 186.9 * keV},
        {"name": f"peak208", "min": 187.2 * keV, "max": 228.8 * keV},
    ]
    if not spectrum_channel:
        channels.pop(0)
    cc.channels = channels

    # projection
    proj = digitizer.add_module("DigitizerProjectionActor", f"{name}_projection")
    channel_names = [c["name"] for c in channels]
    proj.input_digi_collections = channel_names
    proj.spacing = [1.1049 * mm, 1.1049 * mm]
    proj.size = [512, 512]
    proj.write_to_disk = True

    # end
    return digitizer


def add_digitizer_tc99m_wip(sim, crystal_name, name, spectrum_channel=True):
    # create main chain
    mm = gate.g4_units.mm
    digitizer = Digitizer(sim, crystal_name, name)

    # Singles
    sc = digitizer.add_module("DigitizerAdderActor", f"{name}_singles")
    sc.group_volume = None
    sc.policy = "EnergyWeightedCentroidPosition"

    # Hits
    #hc = digitizer.add_module("DigitizerHitsCollectionActor", "hits")
    #hc.attached_to = crystal_name
    #hc.output_filename = ""  # No output
    #hc.attributes = [
    #    "PostPosition",
    #    "TotalEnergyDeposit",
    #    "PreStepUniqueVolumeID",
    #    "PostStepUniqueVolumeID",
    #    "GlobalTime",
    #]

    # detection efficiency
    # ea = digitizer.add_module("DigitizerEfficiencyActor", f"{name}_eff")
    # ea.efficiency = 0.86481  # FAKE

    # energy blurring
    keV = gate.g4_units.keV
    # (3/8” Crystal) = Intrinsic Energy Resolution (Tc-99m @ 20 kcps) UFOV FWHM ≤ 6.3%
    eb = digitizer.add_module("DigitizerBlurringActor", f"{name}_blur")
    eb.blur_attribute = "TotalEnergyDeposit"
    eb.blur_method = "InverseSquare"
    eb.blur_resolution = 0.089  # ???
    eb.blur_reference_value = 140.57 * keV
    #eb.spacing = [1.1049 * mm, 1.1049 * mm]
    eb.write_to_disk = True

    # spatial blurring
    sb = digitizer.add_module("DigitizerSpatialBlurringActor", f"{name}_sp_blur")
    sb.attached_to = crystal_name
    sb.blur_attribute = "PostPosition"
    sb.blur_fwhm = 7.6 * mm  # ???
    sb.keep_in_solid_limits = True

    # energy windows (Energy range. 35-588 keV)
    cc = digitizer.add_module("DigitizerEnergyWindowsActor", f"{name}_energy_window")
    channels = [
        {"name": f"spectrum", "min": 3 * keV, "max": 160 * keV},
        {"name": f"scatter", "min": 114 * keV, "max": 126 * keV},
        {"name": f"peak140", "min": 126.45 * keV, "max": 154.55 * keV},
    ]
    if not spectrum_channel:
        channels.pop(0)
    cc.channels = channels

    # projection
    proj = digitizer.add_module("DigitizerProjectionActor", f"{name}_projection")
    channel_names = [c["name"] for c in channels]
    proj.input_digi_collections = channel_names
    proj.spacing = [1.1049 * mm, 1.1049 * mm]
    proj.size = [512, 512]
    proj.write_to_disk = True

    # end
    return digitizer


def add_digitizer_iodine_wip(sim, crystal_name, name, spectrum_channel=True):
    # create main chain
    mm = gate.g4_units.mm
    digitizer = Digitizer(sim, crystal_name, name)

    # Singles
    sc = digitizer.add_module("DigitizerAdderActor", f"{name}_singles")
    sc.group_volume = None
    sc.policy = "EnergyWinnerPosition"

    # detection efficiency
    # ea = digitizer.add_module("DigitizerEfficiencyActor", f"{name}_eff")
    # ea.efficiency = 0.86481  # FAKE

    # energy blurring
    keV = gate.g4_units.keV
    # (3/8” Crystal) = Intrinsic Energy Resolution (Tc-99m @ 20 kcps) UFOV FWHM ≤ 6.3%
    eb = digitizer.add_module("DigitizerBlurringActor", f"{name}_blur")
    eb.blur_attribute = "TotalEnergyDeposit"
    eb.blur_method = "InverseSquare"
    eb.blur_resolution = 0.089  # ???
    eb.blur_reference_value = 140.57 * keV

    # spatial blurring
    sb = digitizer.add_module("DigitizerSpatialBlurringActor", f"{name}_sp_blur")
    sb.blur_attribute = "PostPosition"
    sb.blur_fwhm = 7.6 * mm  # ???
    sb.keep_in_solid_limits = True

    # energy windows (Energy range. 35-588 keV)
    cc = digitizer.add_module("DigitizerEnergyWindowsActor", f"{name}_energy_window")
    channels = [
        {"name": f"spectrum", "min": 3 * keV, "max": 800 * keV},
        {"name": f"scatter", "min": 232 * keV, "max": 291 * keV},
        {"name": f"peak364", "min": 291 * keV, "max": 436 * keV},
    ]
    if not spectrum_channel:
        channels.pop(0)
    cc.channels = channels

    # projection
    proj = digitizer.add_module("DigitizerProjectionActor", f"{name}_projection")
    channel_names = [c["name"] for c in channels]
    proj.input_digi_collections = channel_names
    proj.spacing = [1.1049 * mm, 1.1049 * mm]
    proj.size = [512, 512]
    proj.write_to_disk = True

    # end
    return digitizer
