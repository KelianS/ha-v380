Feature: Turn the head of a V380 camera

  Scenario: Add a camera
    When I add my camera with its address and its account
    Then it is in Home Assistant with its four arrows

  Scenario: Turn left
    Given my camera is in Home Assistant
    When I press "Pan left"
    Then the camera turns left, then stops

  Scenario Outline: Each arrow its direction
    Given my camera is in Home Assistant
    When I press "<arrow>"
    Then the camera turns <direction>, then stops

    Examples:
      | arrow     | direction |
      | Pan right | right     |
      | Tilt up   | up        |
      | Tilt down | down      |

  Scenario: A longer step
    Given my camera is in Home Assistant
    When I set the step to 900 milliseconds
    And I press "Pan left"
    Then the camera turns left for 900 milliseconds, then stops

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

  Scenario: Not a V380 camera at this address
    When I type the address of something else
    Then I am told that no V380 camera answers there

  Scenario: The camera is off
    Given my camera is in Home Assistant
    When I switch the camera off
    And I press "Pan left"
    Then I am told that the camera does not answer

  Scenario: The password changed
    Given my camera is in Home Assistant
    When the password of the camera changes
    And I press "Pan left"
    Then Home Assistant asks for the new password
    When I type the new password
    And I press "Pan left"
    Then the camera turns left, then stops
