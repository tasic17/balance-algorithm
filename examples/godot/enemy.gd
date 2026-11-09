extends Node


func update_game():
    move_enemy()
    attack_player()
    spawn_wave()


func move_enemy():
    check_collision()
    calculate_speed()


func attack_player():
    calculate_damage()


func spawn_wave():
    create_enemy()


func check_collision():
    pass


func calculate_speed():
    pass


func calculate_damage():
    pass


func create_enemy():
    pass
