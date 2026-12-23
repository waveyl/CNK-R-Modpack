// Compiled with the pinned game's own Catch test suite. These are player
// actions in a disposable world, with no changes to the engine or game data.
#include <algorithm>
#include <cstdlib>
#include <sstream>
#include <string>
#include <vector>

#include "avatar.h"
#include "calendar.h"
#include "cata_catch.h"
#include "character_id.h"
#include "coordinates.h"
#include "dialogue.h"
#include "dialogue_chatbin.h"
#include "effect_on_condition.h"
#include "event.h"
#include "event_bus.h"
#include "game.h"
#include "global_vars.h"
#include "item.h"
#include "item_location.h"
#include "magic.h"
#include "map.h"
#include "map_helpers.h"
#include "map_helpers_tests.h"
#include "monster.h"
#include "mutation.h"
#include "npc.h"
#include "options_helpers.h"
#include "player_helpers.h"
#include "profession.h"
#include "skill.h"
#include "talker.h"
#include "talker_topic.h"
#include "type_id.h"
#include "worldfactory.h"

TEST_CASE( "cnkr_loaded_mods", "[cnkr]" )
{
    // A successful world creation must not silently drop a missing dependency.
    REQUIRE( world_generator->active_world != nullptr );
    const auto &active = world_generator->active_world->active_mod_order;
    const char *expected = std::getenv( "CNKR_MODS" );
    REQUIRE( expected != nullptr );
    std::istringstream list( expected );
    std::string ident;
    while( std::getline( list, ident, ',' ) ) {
        CAPTURE( ident );
        const mod_id id( ident );
        REQUIRE( id.is_valid() );
        CHECK( std::find( active.begin(), active.end(), id ) != active.end() );
    }
}

TEST_CASE( "cnkr_profession_loadouts", "[cnkr]" )
{
    REQUIRE_FALSE( profession::get_all().empty() );
    // Generate real starting items, including nested groups, for both outfits.
    for( const profession &prof : profession::get_all() ) {
        if( prof.src.empty() ) {
            continue;
        }
        const std::string origin = prof.src.back().second.str();
        if( origin == "dda" || origin == "core" || origin == "test_data" ) {
            continue;
        }
        CAPTURE( origin, prof.get_profession_id().str() );
        std::vector<trait_id> traits;
        for( const trait_and_var &entry : prof.get_locked_traits() ) {
            traits.push_back( entry.trait );
        }
        for( const bool male : { false, true } ) {
            for( const item &it : prof.items( male, traits ) ) {
                REQUIRE_FALSE( it.is_null() );
            }
        }
    }
}

static void train_and_learn_strike( avatar &u )
{
    dialogue init( get_talker_for( u ), nullptr );
    const effect_on_condition_id setup( "EOC_perk_ma_initialize" );
    REQUIRE( setup.is_valid() );
    REQUIRE( setup->activate( init ) );
    REQUIRE( u.has_trait( trait_id( "perk_ma_perk_menu" ) ) );
    REQUIRE( u.has_trait( trait_id( "perk_ma_mental_training" ) ) );

    // Each of these skills above level 3 contributes 3% according to Help.
    for( const char *skill : { "cutting", "bashing", "stabbing" } ) {
        u.set_skill_level( skill_id( skill ), 4 );
    }
    const std::string training = "TALK_MA_TRAINING_DURATION";
    dialogue train( get_talker_for( u ), get_talker_for( std::vector<std::string>{ training } ) );
    train.add_topic( training );
    train.gen_responses( train.topic_stack.back() );
    const auto half_hour = std::find_if( train.responses.begin(), train.responses.end(),
    []( const talk_response &choice ) {
        return choice.truetext.translated().find( "30" ) != std::string::npos;
    } );
    REQUIRE( half_hour != train.responses.end() );
    half_hour->success.apply( train );
    REQUIRE( u.activity );
    REQUIRE( process_activity_bounded( u, 3600, 7200 ) );
    CHECK( u.get_value( "exp_bonus" ).dbl() == Approx( 0.09 ) );
    REQUIRE( u.get_value( "num_ma_perks" ).dbl() == 1 );

    // Follow the menu through selection and confirmation in either language.
    const std::string strikes = "TALK_MA_PERK_MENU_STRIKING";
    dialogue menu( get_talker_for( u ), get_talker_for( std::vector<std::string>{ strikes } ) );
    menu.add_topic( strikes );
    menu.gen_responses( menu.topic_stack.back() );
    REQUIRE_FALSE( menu.responses.empty() );
    menu.add_topic( menu.responses.front().success.apply( menu ) );
    REQUIRE( menu.topic_stack.back().id == "TALK_MA_PERK_MENU_SELECT" );
    const trait_id perk( menu.get_value( "trait_id" ).str() );
    REQUIRE( perk.is_valid() );
    REQUIRE_FALSE( u.has_trait( perk ) );
    REQUIRE_FALSE( menu.dynamic_line( menu.topic_stack.back() ).empty() );
    menu.gen_responses( menu.topic_stack.back() );
    REQUIRE_FALSE( menu.responses.empty() );
    REQUIRE( menu.responses.front().success.apply( menu ).id == "TALK_MA_PERK_MENU_MAIN" );
    CHECK( u.has_trait( perk ) );
    CHECK( u.get_value( "num_ma_perks" ).dbl() == 0 );
}

TEST_CASE( "cnkr_perk_melee_system_northen_raider", "[cnkr]" )
{
    clear_avatar();
    clear_map_without_vision();
    avatar &u = get_avatar();
    SECTION( "Earn a point from mental training and learn a strike" ) {
        train_and_learn_strike( u );
    }
    SECTION( "Apply character traits to mental training" ) {
        const effect_on_condition_id finish( "EOC_MA_TRAINING_END" );
        REQUIRE( finish.is_valid() );
        dialogue train( get_talker_for( u ), nullptr );
        // Smart also raises intelligence, which has its own bonus above 8.
        const auto training_rate = [&]() {
            REQUIRE( finish->activate( train ) );
            return u.get_value( "ma_training_bonus" ).dbl() - 0.04 * std::max( 0, u.get_int() - 8 );
        };
        const double base = training_rate();
        const auto check_trait = [&]( const char *name, double bonus ) {
            CAPTURE( name );
            const trait_id trait( name );
            REQUIRE( trait.is_valid() );
            u.set_mutation( trait );
            REQUIRE( u.has_trait( trait ) );
            CHECK( training_rate() - base == Approx( bonus ) );
            u.unset_mutation( trait );
        };
        check_trait( "FASTLEARNER", 0.20 );
        check_trait( "INT_UP", 0.10 );

        // With no other modifiers, a half hour falls short of the first point.
        u.set_value( "ma_training_duration", 30 );
        check_trait( "FORGETFUL", -0.20 );
        CHECK( u.get_value( "ma_training_progress" ).dbl() == Approx( 24.0 ) );
        CHECK( u.get_value( "num_ma_perks" ).dbl() == 0 );
    }
    SECTION( "Resolve techniques that use the target's speed" ) {
        monster &target = spawn_test_monster( "mon_zombie", u.pos_bub() + tripoint_rel_ms( 1, 0, 0 ) );
        target.set_speed_base( 100 );
        target.set_speed_bonus( 0 );
        REQUIRE( target.get_speed() == 100 );
        dialogue hit( get_talker_for( u ), get_talker_for( target ) );
        const auto trigger = [&]( const char *id ) {
            CAPTURE( id );
            const effect_on_condition_id eoc( id );
            REQUIRE( eoc.is_valid() );
            REQUIRE( eoc->activate( hit ) );
        };
        SECTION( "Blanket strike" ) {
            trigger( "EOC_V65_BLANKET_HIT" );
            CHECK( target.get_effect_dur( efftype_id( "perk_blanketed" ) ) == 4_seconds );
        }
        SECTION( "Wrap a grabbed target" ) {
            u.set_mutation( trait_id( "MELEE_PERK_BLANKET" ) );
            item blanket( itype_id( "blanket" ), calendar::turn );
            REQUIRE( u.wield( blanket ) );
            trigger( "EOC_V65_TICK" );
            REQUIRE( u.has_trait( trait_id( "MELEE_PERK_BLANKET_ACTIVE" ) ) );
            target.add_effect( efftype_id( "perk_grabbed" ), 10_seconds );
            trigger( "EOC_V65_BLANKET_WRAP" );
            CHECK( target.get_effect_dur( efftype_id( "perk_blanketed" ) ) == 4_seconds );
            u.remove_weapon();
            trigger( "EOC_V65_TICK" );
            CHECK_FALSE( u.has_trait( trait_id( "MELEE_PERK_BLANKET_ACTIVE" ) ) );
        }
        SECTION( "Spear and sword attacks" ) {
            trigger( "EOC_V59_STAB_EYES" );
            CHECK( u.has_effect( efftype_id( "perk_cd_sp_eyes" ) ) );
            trigger( "EOC_V60_SW_DECAPITATION" );
            CHECK( u.has_effect( efftype_id( "perk_cd_st_sw_decapitation" ) ) );
        }
    }
}

TEST_CASE( "cnkr_VOICEROID_mod", "[cnkr]" )
{
    clear_avatar();
    clear_map_without_vision();
    avatar &u = get_avatar();
    SECTION( "Unpack the emergency bag once" ) {
        item_location bag = u.i_add( item( itype_id( "voiro_gobag_yukari" ), calendar::turn ) );
        REQUIRE( bag );
        u.invoke_item( bag, "effect_on_conditions" );
        CHECK_FALSE( bag );
        CHECK_FALSE( u.has_amount( itype_id( "voiro_gobag_yukari" ), 1 ) );
    }

    // Exercise the actual topics saved by recruitment, including an older
    // companion. The game accepts a misspelled topic ID at load time.
    for( const char *name : { "whitecul", "ankomon", "no7", "mochiko" } ) {
        DYNAMIC_SECTION( "Recruit and talk again to " << name ) {
            const character_id id = get_map().place_npc( point_bub_ms( 25, 25 ),
                                    string_id<npc_template>( name ) );
            g->load_npcs();
            npc *partner = g->find_npc( id );
            REQUIRE( partner != nullptr );
            dialogue meeting( get_talker_for( u ), get_talker_for( *partner ) );
            meeting.add_topic( partner->chatbin.first_topic );
            REQUIRE_FALSE( meeting.dynamic_line( meeting.topic_stack.back() ).empty() );
            meeting.gen_responses( meeting.topic_stack.back() );
            REQUIRE( meeting.responses.size() >= 2 );
            meeting.add_topic( meeting.responses.front().success.apply( meeting ) );
            REQUIRE_FALSE( meeting.dynamic_line( meeting.topic_stack.back() ).empty() );
            meeting.gen_responses( meeting.topic_stack.back() );
            REQUIRE_FALSE( meeting.responses.empty() );
            meeting.responses.front().success.apply( meeting );
            REQUIRE( partner->is_player_ally() );
            REQUIRE( partner->chatbin.first_topic == "TALK_FRIEND" );

            dialogue again( get_talker_for( u ), get_talker_for( *partner ) );
            again.add_topic( partner->chatbin.first_topic );
            again.gen_responses( again.topic_stack.back() );
            CHECK_FALSE( again.responses.empty() );
            g->remove_npc_follower( id );
        }
    }
}

TEST_CASE( "cnkr_NPC_kiritan", "[cnkr]" )
{
    clear_avatar();
    clear_map_without_vision();
    avatar &u = get_avatar();
    for( const std::string &name : { std::string( "KIRITAN" ), std::string( "ST_KIRITAN" ) } ) {
        CAPTURE( name );
        npc partner;
        partner.load_npc_template( string_id<npc_template>( name ) );
        dialogue d( get_talker_for( u ), get_talker_for( partner ) );
        d.add_topic( name == "KIRITAN" ? "TALK_STRANGER_KIRITAN" : "TALK_LOVE_IS_OVER" );
        CHECK_FALSE( d.dynamic_line( d.topic_stack.back() ).empty() );
        d.gen_responses( d.topic_stack.back() );
        REQUIRE_FALSE( d.responses.empty() );
        if( name == "KIRITAN" ) {
            override_option needs( "NO_NPC_FOOD", "false" );
            partner.set_stored_kcal( 42000 );
            d.add_topic( d.responses.front().success.apply( d ) );
            REQUIRE( d.topic_stack.back().id == "TALK_STRANGER2_KIRITAN" );
            d.gen_responses( d.topic_stack.back() );
            REQUIRE_FALSE( d.responses.empty() );
            d.responses.front().success.apply( d );
            CHECK( partner.is_player_ally() );
            CHECK( partner.get_stored_kcal() == 60000 );
            g->remove_npc_follower( partner.getID() );
        }
    }
}

TEST_CASE( "cnkr_Touhou", "[cnkr]" )
{
    clear_avatar();
    clear_map_without_vision();
    avatar &u = get_avatar();
    SECTION( "Open Iku's spellbook and refresh the bonus" ) {
        u.set_mutation( trait_id( "PROF_IKU" ) );
        u.set_dex_base( 12 );
        get_event_bus().send<event_type::opens_spellbook>( u.getID() );
        CHECK( get_globals().get_global_value( "var_iku_bonus" ).dbl() == std::max( 0, u.get_dex() - 8 ) );
    }
    SECTION( "Pay for Nitori's camouflage, then turn it off" ) {
        u.magic->set_mana( 50 );
        dialogue d( get_talker_for( u ), nullptr );
        const effect_on_condition_id toggle( "nitori_opticalcamouflage_eoc" );
        const efftype_id camouflage( "nitori_camouflage" );
        REQUIRE( toggle.is_valid() );
        toggle->activate( d );
        REQUIRE( u.has_effect( camouflage ) );
        CHECK( u.magic->available_mana() == 48 );
        toggle->activate( d );
        CHECK_FALSE( u.has_effect( camouflage ) );
    }
    SECTION( "Cancel Aya's target selection with an earlier location saved" ) {
        // A non-avatar actor leaves the selection unset, like cancelling the UI.
        npc caster;
        caster.magic->set_mana( 30 );
        dialogue d( get_talker_for( caster ), nullptr );
        const tripoint_abs_ms old_target = u.pos_abs() + tripoint_rel_ms( 1, 0, 0 );
        get_globals().set_global_value( "var_aya_fanwind_loc", old_target );
        const effect_on_condition_id wind( "aya_fanwind_eoc" );
        REQUIRE( wind.is_valid() );
        REQUIRE( wind->activate( d ) );
        CHECK( caster.magic->available_mana() == 80 );
        CHECK( get_globals().get_global_value( "var_aya_fanwind_loc" ).tripoint() == old_target );
        get_globals().remove_global_value( "var_aya_fanwind_loc" );
    }
}

TEST_CASE( "cnkr_Touhou_expansion", "[cnkr]" )
{
    clear_avatar();
    clear_map_without_vision();
    avatar &u = get_avatar();
    SECTION( "Spawn the rare rabbit event" ) {
        monster &rabbit = spawn_test_monster( "mon_rabbit", u.pos_bub() + tripoint_rel_ms( 3, 0, 0 ) );
        const spell death( spell_id( "death_rabbit_touhou" ) );
        const auto before = g->all_monsters().items.size();
        // Fixed RNG seed in CI. Exercise the rare event, including the actual
        // spawn, without requiring a save or an interactive session.
        for( int attempt = 0; attempt < 2048 && g->all_monsters().items.size() == before; ++attempt ) {
            death.cast_all_effects( rabbit, rabbit.pos_bub() );
        }
        CHECK( g->all_monsters().items.size() == before + 1 );
    }
    SECTION( "Commit gap coordinates only on successful selection" ) {
        npc caster;
        const tripoint_abs_ms old_target = u.pos_abs() + tripoint_rel_ms( 1, 0, 0 );
        const tripoint_abs_ms selected = u.pos_abs() + tripoint_rel_ms( 2, 0, 0 );
        const effect_on_condition_id place( "gap_generator_place_1_eoc" );
        REQUIRE( place.is_valid() );
        global_variables &vars = get_globals();
        vars.set_global_value( "var_gap_generator_counter", 0 );
        vars.set_global_value( "var_gap_generator_placed_1", 0 );
        vars.set_global_value( "var_gap_generator_loc_1", old_target );
        // Non-avatar queries leave the context untouched. Exercise both the
        // absent value and a coordinate passed as if the picker returned it.
        dialogue cancelled( get_talker_for( caster ), nullptr );
        REQUIRE( place->activate( cancelled ) );
        CHECK( vars.get_global_value( "var_gap_generator_loc_1" ).tripoint() == old_target );
        CHECK( vars.get_global_value( "var_gap_generator_counter" ).dbl() == 0 );
        dialogue confirmed( get_talker_for( caster ), nullptr );
        confirmed.set_value( "touhou_pick_gap_generator_loc_1", selected );
        REQUIRE( place->activate( confirmed ) );
        CHECK( vars.get_global_value( "var_gap_generator_loc_1" ).tripoint() == selected );
        CHECK( vars.get_global_value( "var_gap_generator_placed_1" ).dbl() == 1 );
        CHECK( vars.get_global_value( "var_gap_generator_counter" ).dbl() == 1 );
        vars.remove_global_value( "var_gap_generator_loc_1" );
        vars.remove_global_value( "var_gap_generator_placed_1" );
        vars.remove_global_value( "var_gap_generator_counter" );
    }
}
