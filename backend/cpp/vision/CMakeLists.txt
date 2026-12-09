cmake_minimum_required(VERSION 3.16)
project(dog_vision VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

option(BUILD_VISION_SERVICE "Build the camera service (needs OpenCV + network access for IXWebSocket)" ON)
option(BUILD_TESTS "Build unit tests" ON)

include(FetchContent)
FetchContent_Declare(nlohmann_json
  URL https://github.com/nlohmann/json/releases/download/v3.11.3/json.tar.xz)
FetchContent_MakeAvailable(nlohmann_json)

# Pure logic (posture classification, debouncing, message building): no OpenCV needed.
add_library(vision_core STATIC src/posture.cpp src/tracker.cpp src/events.cpp)
target_include_directories(vision_core PUBLIC src)
target_link_libraries(vision_core PUBLIC nlohmann_json::nlohmann_json)
target_compile_options(vision_core PRIVATE -Wall -Wextra)

if(BUILD_TESTS)
  enable_testing()
  add_executable(vision_tests tests/vision_tests.cpp)
  target_link_libraries(vision_tests PRIVATE vision_core)
  add_test(NAME vision_tests COMMAND vision_tests)
endif()

if(BUILD_VISION_SERVICE)
  find_package(OpenCV REQUIRED COMPONENTS core imgproc videoio dnn)

  set(USE_TLS OFF CACHE BOOL "" FORCE)   # backend is on localhost, plain ws://
  FetchContent_Declare(ixwebsocket
    GIT_REPOSITORY https://github.com/machinezone/IXWebSocket.git
    GIT_TAG v11.4.5)
  FetchContent_MakeAvailable(ixwebsocket)

  add_executable(dog_vision
    src/main.cpp src/config.cpp src/capture.cpp src/yolo_pose.cpp src/backend_link.cpp)
  target_include_directories(dog_vision PRIVATE ${OpenCV_INCLUDE_DIRS})
  target_link_libraries(dog_vision PRIVATE vision_core ixwebsocket ${OpenCV_LIBS} pthread)
  target_compile_options(dog_vision PRIVATE -Wall -Wextra)
endif()
