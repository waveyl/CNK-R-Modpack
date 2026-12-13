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
#include "talker.h"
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
