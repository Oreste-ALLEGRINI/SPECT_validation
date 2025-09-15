#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import opengate as gate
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
    singles.policy = "EnergyWeightedCentroidPosition"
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


def add_source_containers_diff(sim, name, scatter):
    # def
    mm = gate.g4_units.mm
    red = [1, 0.7, 0.7, 0.8]
    blue = [0.5, 0.5, 1, 0.8]
    gray = [0.5, 0.5, 0.5, 1]

    # source glass tube
    glass_tube = sim.add_volume("Tubs", f"{name}")
    glass_tube.rmin = 0 * mm
    glass_tube.rmax = 0.75 * mm
    glass_tube.dz = 70 * mm
    glass_tube.translation = [0, 0, 0]
    # glass_tube.material = "G4_PLEXIGLASS"
    glass_tube.material = "G4_Pyrex_Glass"
    # glass_tube.material = "G4_GLASS_LEAD"
    # glass_tube.material = "G4_GLASS_PLATE"
    glass_tube.color = blue

    # source container
    container = sim.add_volume("Tubs", f"{name}_source_container")
    container.mother = glass_tube
    container.rmin = 0
    container.rmax = 0.5 * mm
    container.dz = 2 * mm
    container.material = "G4_AIR"
    container.color = red

    # support cardboard
    if scatter is False:
        create_wood_material(sim)
        cardboard = sim.add_volume("Box", f"{name}_cardboard")
        cardboard.size = [245 * mm, 75 * mm, 125 * mm]
        cardboard.translation = [0, -cardboard.size[1] / 2 - glass_tube.rmax, 0]
        cardboard.material = "WoodFibers"
        cardboard.color = gray

        # support polystyrene
        polystyrene = sim.add_volume("Box", f"{name}_polystyrene")
        polystyrene.size = [590 * mm, 50 * mm, 400 * mm]
        polystyrene.translation = [
            0,
            cardboard.translation[1] - cardboard.size[1] / 2 - polystyrene.size[1] / 2,
            polystyrene.size[2] / 2 - cardboard.size[2] / 2,
        ]
        polystyrene.material = "G4_POLYSTYRENE"
        polystyrene.color = red

    return glass_tube

def add_source_containers_nodiff(sim, name):
    # def
    mm = gate.g4_units.mm
    red = [1, 0.7, 0.7, 0.8]
    blue = [0.5, 0.5, 1, 0.8]
    gray = [0.5, 0.5, 0.5, 1]

    # source glass tube
    glass_tube = sim.add_volume("Tubs", f"{name}")
    glass_tube.rmin = 0 * mm
    glass_tube.rmax = 0.75 * mm
    glass_tube.dz = 70 * mm / 2.0
    glass_tube.translation = [0, 0, -15 * mm]
    # glass_tube.material = "G4_PLEXIGLASS"
    glass_tube.material = "G4_Pyrex_Glass"
    # glass_tube.material = "G4_GLASS_LEAD"
    # glass_tube.material = "G4_GLASS_PLATE"
    glass_tube.color = blue

    # source container
    container = sim.add_volume("Tubs", f"{name}_source_container")
    container.mother = glass_tube
    container.rmin = 0
    container.rmax = 0.5 * mm
    container.dz = 2 * mm / 2.0
    container.translation = [0, 0, 34 * mm]
    container.material = "G4_AIR"
    container.color = red

    # capilaire 2 
    glass_tube2 = sim.add_volume("Tubs", f"{name}_2")
    glass_tube2.rmin = 0 * mm
    glass_tube2.rmax = 0.75 * mm
    glass_tube2.dz = 70 * mm / 2.0
    glass_tube2.translation = [75 * mm, 0, 35 * mm]
    glass_tube2.material = "G4_Pyrex_Glass"
    glass_tube2.color = blue

    # source2 container
    container2 = sim.add_volume("Tubs", f"{name}_source2_container")
    container2.mother = glass_tube2
    container2.rmin = 0
    container2.rmax = 0.5 * mm
    container2.dz = 70 * mm / 2.0
    container2.translation = [0, 0, 34 * mm]
    container2.material = "G4_AIR"
    container2.color = red
    
    # capilaire 3
    glass_tube3 = sim.add_volume("Tubs", f"{name}_3")
    glass_tube3.rmin = 0 * mm
    glass_tube3.rmax = 0.75 * mm
    glass_tube3.dz = 70 * mm / 2.0
    glass_tube3.translation = [75 * mm, 0, 35 * mm]
    glass_tube3.material = "G4_Pyrex_Glass"
    glass_tube3.color = blue

    # source3 container
    container3 = sim.add_volume("Tubs", f"{name}_source3_container")
    container3.mother = glass_tube2
    container3.rmin = 0
    container3.rmax = 0.5 * mm
    container3.dz = 70 * mm / 2.0
    container3.translation = [0, 0, 34 * mm]
    container3.material = "G4_AIR"
    container3.color = red

    return glass_tube, glass_tube2, glass_tube3

def add_sources_spatial_resolution_diff(sim, name, name2, name3, container, container2, container3, rad="Lu177", aa_volumes=None):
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
    if aa_volumes is not None:
        source.direction.acceptance_angle.volumes = aa_volumes
        source.direction.acceptance_angle.intersection_flag = True
        source.direction.acceptance_angle.skip_policy = "SkipEvents"
    
    source2 = sim.add_source("GenericSource", name2)
    source2.attached_to = container2.name
    source2.particle = "gamma"
    source2.position.type = "cylinder"
    source2.position.radius = container2.rmax
    source2.position.dz = container2.dz
    source2.direction.type = "iso"
    source2.energy.type = "spectrum_discrete"
    source2.energy.spectrum_energies = spectrum.energies
    source2.energy.spectrum_weights = spectrum.weights
    if aa_volumes is not None:
        source2.direction.acceptance_angle.volumes = aa_volumes
        source2.direction.acceptance_angle.intersection_flag = True
        source2.direction.acceptance_angle.skip_policy = "SkipEvents"
    
    source3 = sim.add_source("GenericSource", name3)
    source3.attached_to = container3.name
    source3.particle = "gamma"
    source3.position.type = "cylinder"
    source3.position.radius = container3.rmax
    source3.position.dz = container3.dz
    source3.direction.type = "iso"
    source3.energy.type = "spectrum_discrete"
    source3.energy.spectrum_energies = spectrum.energies
    source3.energy.spectrum_weights = spectrum.weights
    if aa_volumes is not None:
        source3.direction.acceptance_angle.volumes = aa_volumes
        source3.direction.acceptance_angle.intersection_flag = True
        source3.direction.acceptance_angle.skip_policy = "SkipEvents"

    return source, source2, source3

def add_phantom_support(sim, name="phantom_support"):
    """
    Add the experimental phantom support
    """
    # unit
    mm = gate.g4_units.mm
    cm = gate.g4_units.cm
    cm3 = gate.g4_units.cm3
    deg = gate.g4_units.deg
    gcm3 = gate.g4_units.g / cm3
    
    # colors
    red = [1, 0.7, 0.7, 0.1]
    
    phantom_support= sim.add_volume("Tubs", f"{name}")
    phantom_support.mother = "world"
    phantom_support.rmax = 240 * mm
    phantom_support.rmin = 230 * mm
    phantom_support.dz = 100 * cm / 2.0
    phantom_support.sphi = 0 * deg
    phantom_support.dphi = 30 * deg
    phantom_support.translation = [0, 25 * cm, 0]
    phantom_support.rotation = Rotation.from_euler("z", 15, degrees=True).as_matrix()
    phantom_support.material = "G4_PLEXIGLASS"
    phantom_support.color = red
    
    return phantom_support

def add_phantom(sim, name="phantom"):
    """
    Add PMMA_plates to simulate NEMA spatial
    """

    # unit
    mm = gate.g4_units.mm
    cm = gate.g4_units.cm
    cm3 = gate.g4_units.cm3
    deg = gate.g4_units.deg
    gcm3 = gate.g4_units.g / cm3

    # colors
    red = [1, 0.7, 0.7, 0.1]
    white = [1, 1, 1, 0.1]
    
    # global box
    phantom_global = sim.add_volume("Box", f"{name}_global")
    phantom_global = "world"
    phantom_global.size = [20 * cm, 3 * cm, 20 * cm]  #[X, Z, Y]

    # base
    phantom_base = sim.add_volume("Box", f"{name}_base")
    phantom_base.mother = phantom_global.name
    phantom_base.size = [20 * cm, 3 * cm, 5 * cm]
    phantom_base.material = "G4_PLEXIGLASS"
    phantom_base.translation = [0, 0 * cm, -0.25 * cm]
    phantom_base.rotation = Rotation.from_euler("x", 90, degrees=True).as_matrix()
    phantom_base.color = white

    # tubs
    tub1 = sim.add_volume("Tubs", f"{name}_tub1")
    tub1.mother = phantom_global.name
    tub1.rmax = 10 * mm
    tub1.rmin = 0 * mm
    tub1.dz = 15 * cm / 2.0
    tub1.material = "G4_PLEXIGLASS"
    tub1.translation = [-75 * mm, 0 * cm, -25 * mm]
    tub1.rotation = Rotation.from_euler("x", 90, degrees=True).as_matrix()
    tub1_hole = sim.add_volume("Tubs", f"{name}_tub1_hole")
    tub1_hole.mother = tub1.name
    tub1_hole.rmax = 1.6 * mm
    tub1_hole.rmin = 0 * mm
    tub1_hole.dz = 5 * cm / 2.0
    tub1_hole.translation = [0, 0, 5 * cm]
    tub1_hole.material = "G4_AIR"
    tub1.color = white
    
    # tub2
    tub2 = sim.add_volume("Tubs", f"{name}_tub2")
    tub2.mother = phantom_global.name
    tub2.rmax = 10 * mm
    tub2.rmin = 0 * mm
    tub2.dz = 10 * cm / 2.0
    tub2.material = "G4_PLEXIGLASS"
    tub2.translation = [0, 0 * cm, 0 * cm]
    tub2.rotation = Rotation.from_euler("x", 90, degrees=True).as_matrix()
    tub2_hole = sim.add_volume("Tubs", f"{name}_tub2_hole")
    tub2_hole.mother = tub2.name
    tub2_hole.rmax = 1.6 * mm
    tub2_hole.rmin = 0 * mm
    tub2_hole.dz = 5 * cm / 2.0
    tub2_hole.translation = [0, 0, 2.5 * cm]
    tub2_hole.material = "G4_AIR"
    tub2.color = white
    
    # tub3
    tub3 = sim.add_volume("Tubs", f"{name}_tub3")
    tub3.mother = phantom_global.name
    tub3.rmax = 10 * mm
    tub3.rmin = 0 * mm
    tub3.dz = 5 * cm / 2.0
    tub3.material = "G4_PLEXIGLASS"
    tub3.translation = [0, 0 , -25 * mm]
    tub3.rotation = Rotation.from_euler("x", 90, degrees=True).as_matrix()
    tub3_hole = sim.add_volume("Tubs", f"{name}_tub3_hole")
    tub3_hole.mother = tub3.name
    tub3_hole.rmax = 1.6 * mm
    tub3_hole.rmin = 0 * mm
    tub3_hole.dz = 5 * cm / 2.0
    tub3_hole.translation = [0, 0, 0 * cm]
    tub3_hole.material = "G4_AIR"
    tub3.color = white

    return phantom_global

def add_digitizer_tc99m_wip(sim, crystal_name, name, spectrum_channel=True):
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

def add_digitizer_lu177_wip(sim, crystal_name, name, spectrum_channel=True):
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
    eb.blur_method = "Linear"
    eb.blur_resolution = 0.098  # ???
    eb.blur_reference_value = 208 * keV
    eb.blur_slope = 0.052

    # spatial blurring
    sb = digitizer.add_module("DigitizerSpatialBlurringActor", f"{name}_sp_blur")
    sb.attached_to = crystal_name
    sb.blur_attribute = "PostPosition"
    sb.blur_fwhm =  10.6 * mm  # ???
    sb.keep_in_solid_limits = True

    # energy windows (Energy range. 35-588 keV)
    cc = digitizer.add_module("DigitizerEnergyWindowsActor", f"{name}_energy_window")
    channels = [
        {"name": f"spectrum", "min": 3 * keV, "max": 250 * keV},
        {"name": f"scatter", "min": 169.1 * keV, "max": 186.9 * keV},
        {"name": f"peak140", "min": 187.2 * keV, "max": 228.8 * keV},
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
