package demo;

import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestMethod;
import org.springframework.web.bind.annotation.RestController;

/**
 * 方法级 @RequestMapping 显式带 method：这是一条真实路由，
 * 抽取器必须连同它的 HTTP 方法一起抽出来。
 */
@RestController
@RequestMapping("user")
public class UserController {

    @RequestMapping(value = "/info", method = RequestMethod.GET)
    public Object info() {
        return null;
    }
}
