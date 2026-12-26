Feature: Turn the head of a V380 camera

  Scenario: Add a camera
    When I add my camera with its address and its account
    Then it is in Home Assistant with its four arrows

  Scenario Outline: Each arrow its direction
    Given my camera is in Home Assistant
    When I press "<arrow>"
    Then the camera turns <direction> for 300 milliseconds, then stops

    Examples:
      | arrow     | direction |
      | Pan left  | left      |
      | Pan right | right     |
      | Tilt up   | up        |
      | Tilt down | down      |

  Scenario: A longer step
    Given my camera is in Home Assistant
    When I set the step to 900 milliseconds
    And I press "Pan left"
    Then the camera turns left for 900 milliseconds, then stops

  Scenario: The step is kept when Home Assistant restarts
    Given my camera is in Home Assistant
    When I set the step to 900 milliseconds
    And Home Assistant restarts
    And I press "Pan left"
    Then the camera turns left for 900 milliseconds, then stops

  Scenario: A step is never long
    Given my camera is in Home Assistant
    Then the step can only be set from 50 to 2000 milliseconds

  Scenario: Two arrows pressed together
    Given my camera is in Home Assistant
    When I press "Pan left" and "Tilt up" together
    Then the camera turns left and up, 300 milliseconds each, one after the other

  Scenario: A wrong password
    When I add my camera with a wrong password
    Then I am told that the camera refused the password
    And the camera refused it only once

  Scenario: The camera does not give its number
    Given my camera does not give its number
    When I add my camera with its address and its account
    Then I am asked for the number shown in the V380 application
    When I type it
    Then it is in Home Assistant with its four arrows

  Scenario: A wrong number
    Given my camera does not give its number
    When I add my camera with its address and its account
    And I type another number
    Then I am told that the camera does not know this number

  Scenario: Not a V380 camera at this address
    When I type the address of something else
    Then I am told that no V380 camera answers there

  Scenario: Nothing at this address
    When I type an address where nothing is
    Then I am told that nothing answers there

  Scenario: The camera is already in Home Assistant
    Given my camera is in Home Assistant
    When I add my camera with its address and its account
    Then I am told that it is already in Home Assistant

  Scenario: The camera is off
    Given my camera is in Home Assistant
    When I switch the camera off
    And I press "Pan left"
    Then I am told that the camera does not answer

  Scenario: Another camera took the address
    Given my camera is in Home Assistant
    When another V380 camera takes its address
    And I press "Pan left"
    Then I am told that another camera answers at its address

  Scenario: The password changed
    Given my camera is in Home Assistant
    When the password of the camera changes
    And I press "Pan left"
    Then Home Assistant asks for the new password
    When I type the new password
    And I press "Pan left"
    Then the camera turns left, then stops

  Scenario: A wrong new password
    Given Home Assistant asks for the new password of my camera
    When I type a wrong password
    Then I am told that the camera refused the password

  Scenario: The camera is off when I type its new password
    Given Home Assistant asks for the new password of my camera
    When I switch the camera off
    And I type the new password
    Then I am told that nothing answers there
